"""Reusable ML inference service (Step 5, Task D).

Functions:
  classify_clauses(texts)     -> per-clause multi-label predictions
  extract_entities(texts)     -> per-clause entities with exact spans
  detect_restrictions(...)    -> coarse restriction identification (Task C)
  get_model_metadata()        -> model/version/dataset/threshold metadata

Guarantees:
- CPU-only; deterministic given the loaded artifact.
- Never mutates input text; returns new prediction structures.
- Graceful failure: if the artifact is missing/corrupt, classification
  returns empty predictions with `model_available=False` — callers must
  keep the original extracted text untouched.
- Probabilities are model ranking scores, NOT verified correctness.
"""

import json
from functools import lru_cache
from pathlib import Path

from ml.evaluation.metrics import CRITICAL_LABELS, LABELS
from ml.inference.entities import extract_entities_from_text
from ml.preprocessing.text import normalize_clause_text

BASE = Path(__file__).resolve().parents[1]
MODELS_DIR = BASE / "models"
METADATA_PATH = MODELS_DIR / "metadata.json"

# Restriction identification (Task C): labels/entities that indicate a
# policy restricts the insured. Identification only — no severity score,
# no quality judgement, no Pros/Cons.
RESTRICTION_LABELS = {"exclusion", "waiting_period", "co_payment", "deductible", "limitation", "sub_limit"}


@lru_cache(maxsize=1)
def _load_artifact() -> dict | None:
    metadata = _load_metadata()
    if not metadata:
        return None
    artifact_name = metadata.get("artifact")
    if not artifact_name:
        return None
    artifact_path = MODELS_DIR / artifact_name
    if not artifact_path.exists():
        return None
    try:
        import joblib

        return joblib.load(artifact_path)
    except Exception:  # corrupt artifact -> degrade gracefully
        return None


@lru_cache(maxsize=1)
def _load_metadata() -> dict | None:
    if not METADATA_PATH.exists():
        return None
    try:
        return json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def clear_caches() -> None:
    _load_artifact.cache_clear()
    _load_metadata.cache_clear()


def get_model_metadata() -> dict:
    """Model name/version, dataset version, labels, review threshold, etc."""
    metadata = _load_metadata()
    artifact = _load_artifact()
    if metadata is None:
        return {
            "model_available": False,
            "model_name": None,
            "model_version": None,
            "labels": LABELS,
            "reason": "model metadata not found",
        }
    return {
        "model_available": artifact is not None,
        "model_name": metadata["model_name"],
        "model_version": metadata["model_version"],
        "architecture": metadata["architecture"],
        "labels": metadata["labels"],
        "training_dataset_version": metadata["training_dataset_version"],
        "label_schema_version": metadata["label_schema_version"],
        "training_date": metadata["training_date"],
        "review_threshold": metadata["review_threshold"],
        "dataset_sizes": metadata["dataset_sizes"],
        "known_limitations": metadata["known_limitations"],
    }


def classify_clauses(texts: list[str]) -> list[dict]:
    """Multi-label classification. Returns one dict per input text:

    {"labels": [{"label": ..., "probability": ...}], "model_available": bool,
     "review_required": bool, "model_version": str|None}

    Only labels with probability >= 0.5 are returned; `review_required` is
    True when the top probability is below the validation-derived review
    threshold or the model is unavailable.
    """
    artifact = _load_artifact()
    metadata = _load_metadata()
    if artifact is None or metadata is None:
        return [
            {
                "labels": [],
                "model_available": False,
                "review_required": True,
                "model_version": None,
            }
            for _ in texts
        ]

    model = artifact["pipeline"]
    labels = artifact["labels"]
    threshold = artifact.get("review_threshold", 0.5)
    normalized = [normalize_clause_text(t) for t in texts]
    proba = model.predict_proba(normalized)
    if isinstance(proba, list):
        import numpy as np

        proba = np.column_stack([p[:, 1] if p.shape[1] > 1 else p[:, 0] for p in proba])

    results = []
    for row in proba:
        predicted = [
            {"label": labels[int(i)], "probability": round(float(row[int(i)]), 4)}
            for i in range(len(labels))
            if row[int(i)] >= 0.5
        ]
        top_idx = int(row.argmax()) if len(row) else -1
        top = float(row[top_idx]) if top_idx >= 0 else 0.0
        results.append(
            {
                "labels": predicted,
                "top_candidate": (
                    {"label": labels[top_idx], "probability": round(top, 4)}
                    if top_idx >= 0
                    else None
                ),
                "model_available": True,
                # No confident label, or top score below the validation-derived
                # review threshold -> human review required.
                "review_required": top < threshold or not predicted,
                "model_version": artifact["model_version"],
            }
        )
    return results


def extract_entities(texts: list[str]) -> list[list[dict]]:
    """Per-text entities with exact spans in the ORIGINAL text."""
    return [extract_entities_from_text(t) for t in texts]


def detect_restrictions(
    predictions: list[dict],
    entities_per_clause: list[list[dict]],
) -> list[dict]:
    """Identify restriction-bearing clauses (Task C).

    A clause is flagged when a restriction label was predicted OR a
    restriction-typed entity (WAITING_PERIOD/DEDUCTIBLE/CLAIM_DEADLINE)
    is present. Returns the matched labels/entities as evidence — never a
    severity score and never a policy-quality judgement.
    """
    results = []
    for pred, entities in zip(predictions, entities_per_clause, strict=False):
        matched_labels = [
            p["label"] for p in pred.get("labels", []) if p["label"] in RESTRICTION_LABELS
        ]
        matched_entities = [
            e for e in entities
            if e["type"] in ("WAITING_PERIOD", "DEDUCTIBLE", "CLAIM_DEADLINE")
        ]
        results.append(
            {
                "is_restriction": bool(matched_labels or matched_entities),
                "matched_labels": matched_labels,
                "matched_entities": matched_entities,
                "critical_labels": [
                    p["label"] for p in pred.get("labels", []) if p["label"] in CRITICAL_LABELS
                ],
            }
        )
    return results


def run_ml_analysis_for_texts(texts: list[str]) -> list[dict]:
    """Convenience batch: classify + entities + restrictions per clause."""
    predictions = classify_clauses(texts)
    entities = extract_entities(texts)
    restrictions = detect_restrictions(predictions, entities)
    return [
        {"prediction": p, "entities": e, "restriction": r}
        for p, e, r in zip(predictions, entities, restrictions, strict=False)
    ]
