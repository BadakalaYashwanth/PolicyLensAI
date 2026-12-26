# ML Inference API (Step 5)

All endpoints require authentication and enforce document ownership
(other users' documents return 404, never 403-with-data). Predictions are
always labeled as predictions; original extracted text is returned
unchanged. Base path: `/api/v1`.

## Endpoints

### `GET /documents/{id}/ml-results`
Combined per-clause inspection payload (latest analysis attempt).
Query: `page`, `page_size` (≤200), `label` (filter predicted label),
`review_required` (true/false).

Response highlights: `ml_status`, `model_available`, `model_version`,
`review_threshold`, `disclaimer`, summary counts
(`total_clauses`, `clauses_with_predictions`, `clauses_review_required`,
`restrictions_found`), and `clauses[]` each with:
`clause_id`, `clause_number`, `page_number`, `original_text`,
`predicted_labels[]` (`label`, `probability` ≥ 0.5 only),
`top_candidate` (closest label even when below 0.5),
`entities[]` (`type`, `value`, `start`, `end` — offsets into
`original_text`), `restriction` (`is_restriction`, `matched_labels`,
`matched_entities`, `critical_labels`), `review_required`,
`model_name`, `model_version`.

Clauses without prediction rows (ML not yet run / model unavailable) are
still returned with empty predictions so the original text is never hidden.

### `GET /documents/{id}/clause-predictions`
Paginated raw prediction rows (`items[]`, `total`, `ml_status`,
`model_version`). Same per-clause prediction shape, without clause text.

### `GET /documents/{id}/extracted-entities`
Flattened entities across clauses (`clause_id`, `page_number`, `type`,
`value`, `start`, `end`), paginated; optional `entity_type` filter.

### `POST /documents/{id}/run-ml-analysis` → 202
(Re)runs ML for the latest extraction attempt (background task).
Requires extraction `completed`/`review_required`, else **409
`extraction_not_ready`**. Response: `ml_status: "processing"`. Poll
`ml-results` until `ml_status` is `completed | failed | unavailable`.
Note: ML also runs automatically after each successful extraction job;
this endpoint is the explicit re-run path.

### `GET /models`
Public-safe model metadata: `model_available`, `model_name`,
`model_version`, `architecture`, `labels` (15), dataset/label-schema
versions, `training_date`, `review_threshold`, `dataset_sizes`,
`known_limitations`. No internal paths, artifact filenames, or secrets.

## Status semantics (`analyses.ml_status`)

| Value | Meaning |
|---|---|
| `not_started` | ML never ran for this attempt |
| `processing` | Inference running |
| `completed` | Predictions stored for this attempt |
| `failed` | Inference raised; no predictions fabricated |
| `unavailable` | Model artifact/metadata missing or corrupt |

## UI

`GET /documents/{id}/ml` in the frontend (route
`src/app/documents/[id]/ml/page.tsx`) renders this payload as a
developer-facing clause-inspection view: disclaimer banner, summary,
label/review/restriction filters, original text with entity highlights,
label chips with probabilities, "closest match" for below-threshold
clauses, and restriction badges. Links exist from the analysis page and
the extraction-review page. With the mock API (no backend configured) the
page shows clearly labeled sample data only.
