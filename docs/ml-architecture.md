# ML Architecture (Step 5)

## Purpose and boundary

Step 5 adds the machine-learning foundation **on top of** the deterministic
Step 4 extraction pipeline. Nothing from Steps 1–4 was rebuilt: PDF
extraction, OCR, cleaning, section detection and clause segmentation are
reused unchanged. ML consumes `ExtractedClause.normalized_text` and writes
predictions to a new table; it never modifies extracted text.

Out of scope for Step 5 (unchanged boundaries): hybrid rules engine,
retrieval/RAG, LangGraph, LLMs, MCP/email/WhatsApp sending, and the final
Pros/Cons assessment (Step 7).

## Pipeline

```
PDF → (Step 4) extracted clauses ──► ML inference service ──► clause_predictions
                                          │  ├─ classify_clauses()   TF-IDF + One-vs-Rest LogReg
                                          │  ├─ extract_entities()   deterministic regex/context rules
                                          │  └─ detect_restrictions() label/entity evidence only
                                          ▼
                            API (owner-scoped) → clause-inspection UI
```

## Components

| Component | Location | Role |
|---|---|---|
| Dataset generator | `backend/ml/scripts/generate_dataset.py` | Seeded, reproducible fictional dataset (JSONL) |
| Dataset validator | `backend/ml/scripts/validate_dataset.py` | Structural/leakage checks + statistics (`statistics.json`) |
| Text preprocessing | `backend/ml/preprocessing/text.py` | Unicode NFC + whitespace collapse only; negation/numbers never removed |
| Training | `backend/ml/training/train.py` | TF-IDF candidates, validation selection, refit, test evaluation, artifact + metadata |
| Metrics | `backend/ml/evaluation/metrics.py` | Per-class P/R/F1, macro/micro F1, confusion, ECE, threshold selection |
| Entity extraction | `backend/ml/inference/entities.py` | Regex + context rules with exact character spans |
| Inference service | `backend/ml/inference/service.py` | `classify_clauses`, `extract_entities`, `detect_restrictions`, `get_model_metadata`, `run_ml_analysis_for_texts` |
| Persistence | `app/services/ml_service.py`, `clause_predictions` table | One prediction row per clause per analysis attempt |
| API | `app/api/routes/documents.py`, `routes/models.py` | Owner-scoped ML result endpoints + `GET /models` |
| UI | `frontend/src/app/documents/[id]/ml/page.tsx` | Developer clause-inspection view, explicitly labeled predictions |

## Where ML runs

- **Automatic:** after a successful Step 4 extraction job completes,
  `job_service` calls `ml_service.run_ml_analysis` in the same job. ML
  failure only sets `analyses.ml_status` (`failed`/`unavailable`); it never
  fails or alters extraction.
- **On demand:** `POST /documents/{id}/run-ml-analysis` (202 + background
  task) re-runs predictions for the latest extraction attempt. Re-runs are
  idempotent per attempt (previous prediction rows for that attempt are
  replaced; other attempts are untouched).

## Task definitions

### A. Multi-label clause classification (15 labels)

`coverage, exclusion, waiting_period, benefit, co_payment, deductible,
room_rent_limit, sub_limit, claim_condition, definition, renewal,
cancellation, premium, limitation, other`

One-vs-Rest binary classifiers over a TF-IDF union
(word 1–2 grams + char_wb 3–5 grams). A clause may carry several labels;
no single-label forcing. Prediction rule: labels with probability ≥ 0.5.
Each result also carries the `top_candidate` label/probability and a
`review_required` flag (top score below the validation-derived review
threshold, or no label ≥ 0.5).

### B. Entity extraction (10 types)

`MONEY, PERCENTAGE, WAITING_PERIOD, DURATION, DATE, DISEASE, AGE,
COVERAGE_LIMIT, DEDUCTIBLE, CLAIM_DEADLINE`

Deterministic regex + local-context typing (e.g. money near "deductible"
is typed `DEDUCTIBLE`; durations near "waiting" are `WAITING_PERIOD`).
Every entity preserves `start`/`end` character offsets into the original
clause text, the verbatim value, and (via the clause row) the page number.
Values are never converted to invented numbers.

### C. Restriction detection (identification only)

A clause is flagged `is_restriction` when a restriction label
(`exclusion, waiting_period, co_payment, deductible, limitation,
sub_limit`) is predicted **or** a restriction-typed entity
(`WAITING_PERIOD, DEDUCTIBLE, CLAIM_DEADLINE`) is present. The response
carries only the matched labels/entities as evidence. There is **no**
severity score, no quality score, and no Pros/Cons output.

## Trust model

- Predictions are ranking scores, not verified facts. The API and UI say
  so explicitly; low-confidence output routes to human review.
- Fallback: if the model artifact/metadata is missing or corrupt, the
  inference service returns `model_available=False` with empty
  predictions and `review_required=True`; `ml_status` becomes
  `unavailable`. Original text is always served unchanged.
- No internal filesystem paths, secrets, or artifact filenames are exposed
  by the API (model name/version/architecture/labels/threshold only).
