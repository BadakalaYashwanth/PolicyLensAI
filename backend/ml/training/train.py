"""Train/evaluate baseline clause classifiers (Step 5 §7/§9).

Candidates (same TF-IDF union features for a fair comparison):
  A) One-vs-Rest Logistic Regression (native probabilities)
  B) One-vs-Rest Linear SVM, calibrated (CalibratedClassifierCV)

Selection: best validation macro-F1. The winner is refit on train+validation
and evaluated ONCE on the held-out test split (document-level split — no
source leakage). Calibration (ECE) and the review threshold are derived
from the train-only model's validation predictions.
A pretrained transformer was NOT evaluated in Step 5: dataset is small and
templated, TF-IDF is a strong CPU baseline, and transformer inference pulls
in multi-GB torch dependencies; the inference interface allows swapping the
artifact later without API changes (see docs/ml-model-limitations.md).

Usage: python -m ml.training.train
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.svm import LinearSVC

from ml.evaluation.metrics import (
    LABELS,
    choose_review_threshold,
    expected_calibration_error,
    multilabel_report,
)
from ml.inference.entities import extract_entities_from_text
from ml.preprocessing.text import normalize_clause_text

BASE = Path(__file__).resolve().parents[1]
DATASETS = BASE / "datasets"
MODELS = BASE / "models"
MODEL_NAME = "insurance-clause-classifier"
MODEL_VERSION = "1.0.0"


def load_split(name: str) -> tuple[list[str], list[list[str]], list[dict]]:
    records = [
        json.loads(line)
        for line in (DATASETS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    texts = [normalize_clause_text(r["text"]) for r in records]
    return texts, [r["labels"] for r in records], records


def make_features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True
        )),
    ])


def make_model(kind: str):
    features = make_features()
    if kind == "logreg":
        clf = OneVsRestClassifier(
            LogisticRegression(max_iter=1000, C=10, class_weight="balanced", random_state=42)
        )
        return Pipeline([("tfidf", features), ("clf", clf)])
    if kind == "linearsvc":
        base = LinearSVC(C=1.0, class_weight="balanced", random_state=42, max_iter=3000)
        clf = OneVsRestClassifier(CalibratedClassifierCV(base, cv=3))
        return Pipeline([("tfidf", features), ("clf", clf)])
    raise ValueError(kind)


def predict_proba_multi(model, X) -> np.ndarray:
    proba = model.predict_proba(X)
    if isinstance(proba, list):  # OvR returns list per label
        return np.column_stack([p[:, 1] if p.shape[1] > 1 else p[:, 0] for p in proba])
    return np.asarray(proba)


def evaluate_entities(records: list[dict]) -> dict:
    tp = fp = fn = 0
    per_type: dict[str, dict] = {}
    exact_span_matches = 0
    for r in records:
        predicted = extract_entities_from_text(r["text"])
        gold = r.get("entities", [])
        gold_keys = {(e["type"], e["start"], e["end"]) for e in gold}
        pred_keys = {(p["type"], p["start"], p["end"]) for p in predicted}
        # type accuracy: span matches ignoring type
        gold_spans = {(e["start"], e["end"]) for e in gold}
        pred_spans = {(p["start"], p["end"]) for p in predicted}
        exact_span_matches += len(gold_spans & pred_spans)
        for key in gold_keys | pred_keys:
            per_type.setdefault(key[0], {"tp": 0, "fp": 0, "fn": 0})
        tp += len(gold_keys & pred_keys)
        fp += len(pred_keys - gold_keys)
        fn += len(gold_keys - pred_keys)
        for k in gold_keys & pred_keys:
            per_type[k[0]]["tp"] += 1
        for k in pred_keys - gold_keys:
            per_type[k[0]]["fp"] += 1
        for k in gold_keys - pred_keys:
            per_type[k[0]]["fn"] += 1
    def prf(t, f, n):
        p = t / (t + f) if t + f else 0.0
        rc = t / (t + n) if t + n else 0.0
        f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
        return {"precision": round(p, 4), "recall": round(rc, 4), "f1": round(f1, 4)}
    total_gold = tp + fn
    return {
        "overall": prf(tp, fp, fn),
        "per_type": {k: prf(v["tp"], v["fp"], v["fn"]) for k, v in sorted(per_type.items())},
        "exact_span_match_rate": round(exact_span_matches / total_gold, 4) if total_gold else 0.0,
        "tp": tp, "fp": fp, "fn": fn,
    }


def main() -> int:
    mlb = MultiLabelBinarizer(classes=LABELS)
    X_train, y_train_raw, _ = load_split("train")
    X_val, y_val_raw, _ = load_split("validation")
    X_test, y_test_raw, test_records = load_split("test")
    y_train = mlb.fit_transform(y_train_raw)
    y_val = mlb.transform(y_val_raw)
    y_test = mlb.transform(y_test_raw)
    print(f"train={len(X_train)} validation={len(X_val)} test={len(X_test)}")

    results = {}
    val_predictions = {}
    for kind in ("logreg", "linearsvc"):
        model = make_model(kind)
        model.fit(X_train, y_train)
        val_proba = predict_proba_multi(model, X_val)
        val_pred = (val_proba >= 0.5).astype(int)
        report = multilabel_report(y_val, val_pred)
        results[kind] = report
        val_predictions[kind] = (model, val_proba, val_pred)
        print(f"{kind}: validation macroF1={report['macro_f1']} microF1={report['micro_f1']}")

    winner = max(results, key=lambda k: results[k]["macro_f1"])
    print(f"selected: {winner} (best validation macro-F1)")

    # Calibration + review threshold from the winner's VALIDATION predictions.
    _, val_proba, val_pred = val_predictions[winner]
    max_conf = val_proba.max(axis=1)
    top_correct = (val_pred[np.arange(len(y_val)), val_proba.argmax(axis=1)] == y_val[np.arange(len(y_val)), val_proba.argmax(axis=1)]).astype(float)
    # correctness of the top-1 label prediction
    top_pred = val_proba.argmax(axis=1)
    top_correct = y_val[np.arange(len(y_val)), top_pred].astype(float)
    ece = expected_calibration_error(max_conf, top_correct)
    threshold = choose_review_threshold(max_conf, top_correct)
    print(f"validation ECE(top-label)={ece} review_threshold={threshold}")

    # Refit winner on train+validation; evaluate once on held-out test.
    final_model = make_model(winner)
    final_model.fit(X_train + X_val, np.vstack([y_train, y_val]))
    test_proba = predict_proba_multi(final_model, X_test)
    test_pred = (test_proba >= 0.5).astype(int)
    test_report = multilabel_report(y_test, test_pred)
    print(f"TEST macroF1={test_report['macro_f1']} microF1={test_report['micro_f1']}")
    for label in ("exclusion", "waiting_period", "co_payment", "deductible", "coverage"):
        pc = test_report["per_class"][label]
        print(f"  {label}: P={pc['precision']} R={pc['recall']} F1={pc['f1']} support={pc['support']}")

    entity_report = evaluate_entities(test_records)
    print(f"entities(test): {entity_report['overall']}")

    MODELS.mkdir(parents=True, exist_ok=True)
    artifact_path = MODELS / f"{MODEL_NAME}_v{MODEL_VERSION}.pkl"
    joblib.dump(
        {
            "pipeline": final_model,
            "labels": LABELS,
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "review_threshold": threshold,
            "architecture": winner,
            "feature_union": "word_tfidf(1-2)+char_wb_tfidf(3-5)",
        },
        artifact_path,
    )
    metadata = {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "architecture": winner,
        "candidates_evaluated": {k: {"macro_f1_validation": v["macro_f1"], "micro_f1_validation": v["micro_f1"]} for k, v in results.items()},
        "training_dataset_version": "1.0.0",
        "training_date": datetime.now(timezone.utc).isoformat(),
        "label_schema_version": "1.0.0",
        "labels": LABELS,
        "review_threshold": threshold,
        "threshold_basis": "lowest threshold (0.30-0.90 sweep) with >=0.85 top-1 accuracy on retained validation predictions; fallback 0.5",
        "validation_calibration_ece_top_label": ece,
        "test_evaluation": test_report,
        "entity_evaluation_test": entity_report,
        "dataset_sizes": {"train": len(X_train), "validation": len(X_val), "test": len(X_test)},
        "artifact": artifact_path.name,
        "dependencies": {"scikit-learn": sklearn.__version__},
        "known_limitations": [
            "Trained only on hand-authored fictional synthetic clauses; real-world policy wording will differ.",
            "Probabilities are ranking scores, not verified correctness; low-confidence predictions route to human review.",
            "Transformer models not evaluated in Step 5 (small templated dataset; multi-GB torch footprint).",
            "Entity extraction is deterministic regex/context rules, not learned NER.",
        ],
    }
    (MODELS / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"saved {artifact_path.name} + metadata.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
