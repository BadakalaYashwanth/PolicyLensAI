# Evidence Validation Plan — PolicyLens AI

> A single shared **Finding schema** carries every analysis result from extraction through UI and report. Confidence is metadata, never a verdict.

## 1. Shared Finding schema

| Field | Type | Description |
|-------|------|-------------|
| `finding_id` | str (UUID) | Unique per finding. |
| `category` | enum | coverage, benefit, exclusion, waiting_period, copayment, deductible, room_rent, sub_limit, claim_condition, duration, other. |
| `title` | str | Short human title. |
| `explanation` | str | Plain-language explanation (from LLM). |
| `document_id` | UUID | Owning document. |
| `page_number` | int \| null | Source page (null if not locatable). |
| `clause_reference` | str \| null | Clause id / section label. |
| `supporting_excerpt` | str \| null | Verbatim text from the policy. |
| `ml_prediction` | object \| null | `{model, label, confidence}` from ML stage. |
| `confidence_score` | float \| null | 0–1; **model signal only**. |
| `evidence_status` | enum | see §2. |
| `human_review_requirement` | bool | True when below confidence / ambiguous. |

## 2. Evidence statuses

| Status | Meaning | UI/report treatment |
|--------|---------|---------------------|
| `Explicitly stated` | Direct clause quote supports it. | Show excerpt + page. |
| `Derived from stated conditions` | Logically follows from stated clauses. | Show source + derivation note. |
| `Partially supported` | Some but not all support; gaps remain. | Show what supports + what's missing. |
| `Not found` | No supporting clause located. | Label clearly; do not assert. |
| `Requires review` | Low confidence / ambiguous. | Flag for human; soft UI badge. |

## 3. Validation flow
1. Rule/ML produces a candidate finding.
2. **Retrieval**: fetch exact excerpt + page for the claim.
3. **Match check**: does the excerpt actually support the claim?
   - Yes → `Explicitly stated` or `Derived…`.
   - Partial → `Partially supported`.
   - No match → `Not found`.
4. **Confidence gate**: if `confidence_score < threshold(category)` → `human_review_requirement = true`.
5. **LLM guardrail**: LLM may elaborate explanation but cannot upgrade `Not found` to `Explicitly stated`.

## 4. Confidence handling rules
- `confidence_score` stored but **never** rendered as "this is true."
- If shown at all (admin/debug only), labeled "model confidence, not policy verification."
- Deterministic rule facts take precedence over ML when they conflict; conflict → `Requires review`.

## 5. Storage & traceability
- Findings persisted in `analysis_findings` (see database-change-plan.md).
- Each finding links `document_id` → `report_id` for audit.
- `ml_execution_records` keep the model version + inputs that produced `ml_prediction`.

## 6. Reuse notes (greenfield)
- This schema is the contract between backend stages, frontend, report generator, and MCP delivery.
- Define once in `backend/app/schemas/finding.py` (Pydantic) and mirror in frontend types.
