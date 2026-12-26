# API Contracts — PolicyLens AI (Step 3)

Base: `/api/v1` · Auth: `Authorization: Bearer <JWT>` (all except health/register/login) ·
Errors: `{"detail": "<safe message>", "code": "<machine_code>"}` (422 validation
arrays also possible from Pydantic). Internal paths/exceptions are never returned.

## Health
`GET /health` → `{"status":"ok","service":"policylens-api","version":"step3"}`

## Auth
| Endpoint | Body | Success |
|---|---|---|
| `POST /auth/register` | `{email, password≥8}` | 201 `{access_token, token_type, user{id,email}}` |
| `POST /auth/login` | `{email, password}` | 200 same shape; generic 401 on bad credentials |
| `GET /auth/me` | — | `{id, email}` |

Duplicate email → 409 `email_taken`. Auth POSTs rate-limited per IP
(`AUTH_RATE_LIMIT`, default 30/min → 429 `rate_limited`).

## Documents
| Endpoint | Description |
|---|---|
| `POST /documents/upload` (multipart `file`) | 201 `{document_id, filename, status:"uploaded", message}`. Validates extension/MIME/`%PDF-` signature/empty/size(413)/duplicate-per-owner(409). |
| `GET /documents?page&page_size&status&search&sort` | `{items[DocumentPublic], total, page, page_size}`; owner-scoped; `storage_key` never exposed. |
| `GET /documents/{id}` | DocumentPublic; other users' docs → 404. |
| `GET /documents/{id}/status` | `{document_id, filename, document_status, analysis_status, job_status, error_code, error_message, uploaded_at, updated_at}` — poll target (frontend: 1.5s). |
| `POST /documents/{id}/analyse` | 202 `{document_id, analysis_id, job_id, status:"queued"}`; 409 if already queued/processing. |
| `GET /documents/{id}/analysis` | Latest `AnalysisResultOut` (see below); 404 if none yet. |
| `POST /documents/{id}/ask` | 501 `assistant_not_ready` (Steps 8–9); ownership checked first. |
| `POST /documents/{id}/report/generate` | 501 `report_not_ready` (Step 10); ownership checked. |
| `GET /documents/{id}/report` | 404 if no report exists; else 501 until Step 10. |

`DocumentPublic`: `{id, original_filename, file_size, mime_type, processing_status, uploaded_at, updated_at}`

## Analyses & jobs
| Endpoint | Description |
|---|---|
| `GET /analyses` | History: `[{id, document_id, document_name, analysis_date, status, report_available}]` (owner-scoped, newest first). |
| `GET /analyses/{id}` | AnalysisPublic (status + timestamps + safe errors). |
| `GET /jobs/{id}` | JobPublic (status + timestamps + safe errors). |

## Analysis result shape (`AnalysisResultOut`)
```json
{
  "analysis_id": "…", "document_id": "…", "status": "completed",
  "overview": {"insurer": null, "policy_name": null, "policy_type": null,
               "premium": null, "sum_insured": null, "policy_period": null,
               "waiting_periods": null, "copayment": null, "important_conditions": null},
  "pros": [], "cons": [], "questions": [],
  "pipeline_pending": true
}
```
`FindingOut` (populated from Step 6): `{id, kind, category, title, explanation,
importance, supporting_excerpt, page_number, clause_reference, confidence,
evidence_status, extra}`. `pipeline_pending=true` in Step 3 tells the frontend
to render honest "Not found" states instead of content.

## Reports (foundation)
`GET /reports/{id}` → stored metadata or 404 ·
`POST /reports/{id}/generate`, `GET /reports/{id}/download` → ownership-checked 501
until Step 10. No fabricated reports are ever generated in Step 3.

## Step 4 extraction endpoints (all owner-scoped, latest analysis)
| Endpoint | Description |
|---|---|
| `GET /documents/{id}/pages?page&page_size` (alias `/extracted-text`) | Per-page normalized text + method/status/OCR metadata; `{document_id, pages[], total_pages, page, page_size}` |
| `GET /documents/{id}/sections` | Detected sections (title, category, start/end pages) |
| `GET /documents/{id}/clauses?page&page_size&category&section_id` | Segmented clauses (number, category, text, page) |
| `GET /documents/{id}/extracted-fields` | 36 core fields incl. explicit `not_found` rows (value/page/clause/method/status) |
| `GET /documents/{id}/tables` | Extracted tables (headers/rows, ok/needs_review) |
| `GET /documents/{id}/processing-status` | Status + granular stage + full processing log |
| `POST /documents/{id}/reprocess` | 202 new analysis+job (409 while queued/processing) |
`GET /documents/{id}/status` additionally returns `processing_stage` and
`extraction_status`. Details: `pdf-processing-architecture.md`, `information-extraction-schema.md`.

## Step 5 ML endpoints (all owner-scoped, latest analysis; predictions only)
| Endpoint | Description |
|---|---|
| `GET /documents/{id}/ml-results?page&page_size&label&review_required` | Per-clause original text + predicted labels/entities/restriction + disclaimer + summary counts |
| `GET /documents/{id}/clause-predictions?page&page_size` | Paginated prediction rows + `ml_status` + `model_version` |
| `GET /documents/{id}/extracted-entities?page&page_size&entity_type` | Flattened entities with exact spans + page |
| `POST /documents/{id}/run-ml-analysis` | 202 background (re)run; 409 `extraction_not_ready` until extraction completes |
| `GET /models` | Public-safe model metadata (name/version/architecture/labels/threshold/limitations) |

`analyses.ml_status`: `not_started | processing | completed | failed | unavailable`.
ML auto-runs after successful extraction. Predictions never modify extracted
text and are never presented as verified facts. Details: `ml-inference-api.md`.

## Step 6 hybrid analysis endpoints (owner-scoped)
| Endpoint | Description |
|---|---|
| `POST /documents/{id}/run-analysis` | 202 background (re)run of hybrid engine (ensures ML ran); 409 until extraction completes |
| `GET /analyses/{id}/status` | hybrid/ml/extraction statuses + findings/executions/conflicts/review/unsupported counts |
| `GET /analyses/{id}/summary` | Overview (nullable fields) + coverage/restrictions/gaps lists + disclaimer |
| `GET /analyses/{id}/findings?page&page_size&category` | Evidence-grounded findings (rule, ML snapshot, validation status) |
| `GET /analyses/{id}/evidence?page&page_size` | Flattened deduplicated evidence refs |
| `GET /analyses/{id}/conflicts` | Open conflicts (never auto-resolved) |

Hybrid auto-runs after ML in the extraction job. Status payloads additively
include `analysis_id`, `ml_status`, `hybrid_status`. Details:
`hybrid-engine-architecture.md`, `finding-schema.md`.

## Step 7 presentation endpoints (owner-scoped)
| Endpoint | Description |
|---|---|
| `GET /analyses/{id}/pros?page&page_size` | Evidence-backed Pros (coverage/benefit) |
| `GET /analyses/{id}/cons?page&page_size` | Evidence-backed Cons (restrictions; never missing-info) |
| `GET /analyses/{id}/questions?page&page_size` | Questions linked to real findings |
| `GET /analyses/{id}/overview` | Step 4 overview fields (null when not found) |
| `GET /analyses/{id}/findings/{finding_id}` | Single presentation finding |
| `GET /analyses/{id}/findings/{finding_id}/evidence` | Clause/page/section/excerpt evidence detail |
| `POST /analyses/{id}/findings/{finding_id}/feedback` | 201; types: helpful/unclear/evidence_mismatch/incorrect_explanation/missing_information |
| `GET /analyses/{id}/findings/{finding_id}/feedback` | Owner's feedback list |

The Step 3 `GET /documents/{id}/analysis` endpoint now also returns these
rows. Details: `finding-validation.md`, `finding-feedback.md`.

## Step 8 assistant endpoints (owner-scoped)
| Endpoint | Description |
|---|---|
| `POST /assistant/conversations` | Create conversation (body: `document_id`, optional `analysis_id`); 201 + policy-specific `initial_suggestions`; 409 until extraction completes |
| `GET /assistant/conversations?page&page_size&document_id` | List own conversations |
| `GET /assistant/conversations/{id}` | Conversation + persisted message history (explanation/evidence/limitations/follow-ups) |
| `POST /assistant/conversations/{id}/messages` | Ask (`{content}`, ≤1000 chars); returns user+assistant messages; 429 rate-limited at 30/min/user |
| `DELETE /assistant/conversations/{id}` | Delete conversation + messages (204) |

Assistant messages carry `evidence_status` (`explicitly_stated | derived |
partially_supported | not_found | conflicting | requires_review`), verbatim
evidence refs (clause/page/section/category/score) and follow-up suggestions.
The legacy `POST /documents/{id}/ask` 501 stub is superseded (frontend no
longer calls it). Details: `step-8-api-documentation.md`,
`step-8-rag-llm-architecture.md`, `step-8-security.md`.

## Frontend mapping (summary)
`frontend/src/lib/api.ts` HttpApiService maps snake_case DTOs → camelCase UI types,
backend statuses → frontend processing stages, and attaches the stored JWT.
Delete surfaces the server's safe message as a UI error (no fake success);
the assistant now uses the real conversation API (mock mode stays labelled).
