# ML Evaluation Results (Step 5)

All numbers below are produced by `backend/ml/training/train.py` on the
document-level held-out test split (241 clauses from 3 fictional documents
the model never saw in training or validation) and stored in
`backend/ml/models/metadata.json`. Test phrasings include templates that
appear **only** in test documents, so these figures measure generalization
to unseen wording — expect lower scores than validation, and that gap is
the honest signal.

## Clause classification (selected model: TF-IDF + One-vs-Rest Logistic Regression)

| Split | Macro-F1 | Micro-F1 |
|---|---|---|
| Validation (108 clauses) | 0.9895 | 0.9918 |
| **Test (241 clauses, unseen phrasings)** | **0.8669** | **0.8739** |

### Critical labels on test (precision is perfect; recall is the weakness)

| Label | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| exclusion | 1.000 | 0.875 | 0.933 | 24 |
| waiting_period | 1.000 | 0.810 | 0.895 | 21 |
| coverage | 1.000 | 0.807 | 0.893 | 31 |
| co_payment | 1.000 | 0.688 | 0.815 | 16 |
| deductible | 1.000 | 0.647 | 0.786 | 17 |

Reading: when the model predicts a critical label it is right (no false
alarms on test), but it **misses** roughly 1 in 8 exclusions and 1 in 3
deductibles written in phrasings it has never seen. Product implication:
never hide clauses because the model said nothing — the UI always shows
the full original text, and no-label clauses are flagged for review.

### Full per-class test results

| Label | P | R | F1 | Support |
|---|---|---|---|---|
| coverage | 1.000 | 0.807 | 0.893 | 31 |
| exclusion | 1.000 | 0.875 | 0.933 | 24 |
| waiting_period | 1.000 | 0.810 | 0.895 | 21 |
| benefit | 1.000 | 0.700 | 0.824 | 10 |
| co_payment | 1.000 | 0.688 | 0.815 | 16 |
| deductible | 1.000 | 0.647 | 0.786 | 17 |
| room_rent_limit | 1.000 | 0.647 | 0.786 | 17 |
| sub_limit | 1.000 | 0.700 | 0.824 | 20 |
| claim_condition | 1.000 | 0.667 | 0.800 | 18 |
| definition | 1.000 | 0.647 | 0.786 | 17 |
| renewal | 1.000 | 0.786 | 0.880 | 14 |
| cancellation | 1.000 | 1.000 | 1.000 | 18 |
| premium | 1.000 | 1.000 | 1.000 | 17 |
| limitation | 1.000 | 0.923 | 0.960 | 13 |
| other | 1.000 | 0.700 | 0.824 | 10 |

Confusion summary (per label, test): FP = 0 for every label; FN ranges
0 (cancellation, premium) to 6 (coverage). The model errs by omission on
novel phrasing, not by hallucination. Linear SVM candidate tied on
validation (macro-F1 0.9895) and was not selected.

## Entity extraction on test (exact span + type)

| Metric | Value |
|---|---|
| Precision | 0.747 |
| Recall | 0.742 |
| F1 | 0.745 |
| Exact-span match rate (ignoring type) | 0.810 |

Per type (F1): AGE 1.000 · PERCENTAGE 1.000 · DISEASE 0.944 ·
WAITING_PERIOD 0.923 · DURATION 0.880 · CLAIM_DEADLINE 0.800 ·
DEDUCTIBLE 0.690 · COVERAGE_LIMIT 0.579 · MONEY 0.552.
DATE does not occur in the synthetic templates (unit-tested separately).

Interpretation: spans are usually found (81% exact-span); the dominant
residual error is **typing** boundary cases between `MONEY` and
`COVERAGE_LIMIT`/`DEDUCTIBLE` where gold intent depends on sentence role.
This is a known rule-based limitation (see ml-model-limitations.md), not
hidden: entity chips in the UI show the type, and the verbatim text is
always adjacent.

## Calibration and review threshold

- Validation top-label expected calibration error (ECE, 10 bins):
  **0.0248** — predicted probabilities track empirical correctness well
  on validation text.
- Review threshold: **0.30**, derived *from validation* (lowest threshold
  in a 0.30–0.90 sweep whose retained predictions reach ≥0.85 top-1
  accuracy; fallback 0.5). It is this model's threshold on this dataset —
  there is no universal 0.5/0.3 "confidence" rule, and none is claimed.
- Runtime rule: `review_required` when the top probability is below the
  threshold **or** no label reaches 0.5.

## What these numbers do NOT mean

- They are measured on hand-authored fictional templated text. Real
  policies (OCR noise, tables, cross-references, novel vocabulary) will
  score lower. Any future real-data evaluation needs its own held-out set.
- Probabilities are ranking scores for triage, never proof a clause was
  understood correctly, and never a policy-quality/risk score.
