# Finding Schema (Step 6 §9)

Two new tables back the unified finding contract. Step 3's
`analysis_findings` (pro/con/question) is unchanged and reserved for
Step 7's presentation layer.

## `insurance_findings`

| Field | Type | Notes |
|---|---|---|
| id, document_id, analysis_id | GUID | Ownership via analysis/document |
| category | string | coverage, exclusion, waiting_period, co_payment, deductible, room_rent_limit, sub_limit, claim_condition, missing_information |
| title | string | e.g. "Initial waiting period" |
| summary / detailed_explanation | text | From explainer (method recorded) |
| explanation_method | string | `template` (default), `llm`, or `none_insufficient_evidence` |
| extracted_value | text|null | Verbatim entity/field value; null when not stated |
| original_clause_text / supporting_excerpt | text|null | Stored original; excerpt is a verbatim substring |
| evidence_json | text (JSON list) | [{clause_id, page_number, excerpt, relation?, retrieval_score?}] — multiple refs supported |
| page_number, clause_id | int/GUID|null | Primary evidence |
| rule_id | string|null | e.g. WAITING_PREEXISTING_002 |
| ml_prediction_json | text (JSON) | Labels + top candidate + review flag snapshot |
| model_version | string|null | Step 5 model version |
| evidence_status | string | explicitly_stated · derived · partially_supported · not_found · ambiguous · conflicting |
| validation_status | string | verified_excerpt · partially_supported · unsupported · conflicting · requires_human_review |
| confidence_metadata_json | JSON | top_probability, prompt_version, explainer, validation_reasons, retrieval_diagnostics, rule_detail |
| requires_review | bool | Routing flag for humans |
| created_at | timestamp | |

## `rule_executions`

One audit row per rule per attempt (matched or not): `rule_id, category,
status (matched/not_matched/insufficient_evidence/requires_review/
conflicting_evidence), extracted_value, clause_id, page_number,
evidence_status, detail_json` (incl. the not-proof reason for
`not_matched`). This makes "rules never ran" distinguishable from
"nothing matched".

## `analysis_conflicts`

`conflict_type, severity (low/medium/high), description,
related_evidence_json [{clause_id, page_number, excerpt, value}],
resolution_status (open), requires_review (true), created_at`.
Conflicts are never auto-resolved in Step 6.

## API view

`GET /analyses/{id}/findings` returns the §9 shape (camelCase in the
frontend types). `GET /analyses/{id}/summary` aggregates overview fields
from Step 4 extractions (null when not found — never invented) plus
coverage/restriction/gap title lists. No policy quality score exists
anywhere in this schema.
