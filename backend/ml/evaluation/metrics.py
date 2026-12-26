"""Classification evaluation metrics + confidence calibration (Step 5 §9)."""

import numpy as np
from sklearn.metrics import f1_score, precision_recall_fscore_support

LABELS = [
    "coverage", "exclusion", "waiting_period", "benefit", "co_payment",
    "deductible", "room_rent_limit", "sub_limit", "claim_condition",
    "definition", "renewal", "cancellation", "premium", "limitation", "other",
]

# Categories the brief calls out as materially affecting user understanding.
CRITICAL_LABELS = ["exclusion", "waiting_period", "co_payment", "deductible", "coverage"]


def multilabel_report(y_true, y_pred) -> dict:
    """Per-class P/R/F1, macro/micro F1, confusion counts per label."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=list(range(len(LABELS))),
        average=None, zero_division=0,
    )
    per_class = {}
    for i, label in enumerate(LABELS):
        tp = int(((y_true[:, i] == 1) & (y_pred[:, i] == 1)).sum())
        fp = int(((y_true[:, i] == 0) & (y_pred[:, i] == 1)).sum())
        fn = int(((y_true[:, i] == 1) & (y_pred[:, i] == 0)).sum())
        tn = int(((y_true[:, i] == 0) & (y_pred[:, i] == 0)).sum())
        per_class[label] = {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
            "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        }
    return {
        "per_class": per_class,
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "micro_f1": round(float(f1_score(y_true, y_pred, average="micro", zero_division=0)), 4),
        "samples_f1": round(float(f1_score(y_true, y_pred, average="samples", zero_division=0)), 4),
        "critical_labels_f1": {k: per_class[k]["f1"] for k in CRITICAL_LABELS},
    }


def expected_calibration_error(confidences, correct, bins: int = 10) -> float:
    """ECE over top-label confidence vs correctness."""
    confidences = np.asarray(confidences, dtype=float)
    correct = np.asarray(correct, dtype=float)
    if len(confidences) == 0:
        return 0.0
    ece = 0.0
    edges = np.linspace(0.0, 1.0, bins + 1)
    for i in range(bins):
        mask = (confidences > edges[i]) & (confidences <= edges[i + 1]) if i else (confidences <= edges[1])
        n = int(mask.sum())
        if n == 0:
            continue
        ece += (n / len(confidences)) * abs(float(correct[mask].mean()) - float(confidences[mask].mean()))
    return round(float(ece), 4)


def choose_review_threshold(confidences, correct, target_retained_accuracy: float = 0.85) -> float:
    """Lowest threshold whose retained (confidence >= t) accuracy meets target.

    Determined from validation predictions (never a universal constant).
    Falls back to 0.5 when no threshold in [0.3, 0.9] reaches the target.
    """
    confidences = np.asarray(confidences, dtype=float)
    correct = np.asarray(correct, dtype=float)
    for t in np.arange(0.30, 0.901, 0.05):
        retained = confidences >= t
        if retained.sum() < 10:
            continue
        if float(correct[retained].mean()) >= target_retained_accuracy:
            return round(float(t), 2)
    return 0.5
