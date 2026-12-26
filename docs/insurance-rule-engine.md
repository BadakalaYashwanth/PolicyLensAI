# Insurance Rule Engine (Step 6 §4–5)

Deterministic rules over structured context (stored clauses + ML
predictions + extracted fields). Rules never read raw PDFs and never
invent values: every `extracted_value` is a verbatim entity/field string.

## Rules implemented (17)

| Rule ID | Category | Fires when | Value |
|---|---|---|---|
| COVERAGE_001 | coverage | clause predicted `coverage` | COVERAGE_LIMIT entity if present |
| EXCLUSION_001 | exclusion | clause predicted `exclusion` | DISEASE entity if present; full wording preserved in excerpt |
| WAITING_INITIAL_001 | waiting_period | WAITING_PERIOD entity, no PED/disease scope | verbatim duration |
| WAITING_PREEXISTING_002 | waiting_period | pre-existing context (+ WAITING_PERIOD or DURATION entity in waiting-labelled clause) | verbatim duration |
| WAITING_DISEASE_003 | waiting_period | disease entity + waiting entity, not PED | verbatim duration |
| COPAYMENT_001 | co_payment | clause predicted `co_payment` | PERCENTAGE entity; AGE entity recorded as age_condition only if stated |
| DEDUCTIBLE_001 | deductible | DEDUCTIBLE entity | verbatim amount; frequency only if words like "each claim" appear |
| ROOM_RENT_001 | room_rent_limit | clause predicted `room_rent_limit` | MONEY/COVERAGE_LIMIT entity; per-day/ICU/proportionate cues recorded as detail flags |
| SUBLIMIT_001 | sub_limit | clause predicted `sub_limit` | MONEY entity; disease recorded if present |
| CLAIM_001 | claim_condition | clause predicted `claim_condition` | — (condition stated) |
| CLAIM_002 | claim_condition | CLAIM_DEADLINE entity | verbatim deadline |
| MISSING_SUM_INSURED_001 | missing_information | sum_insured field not found | null (not_found) |
| MISSING_PREMIUM_002 | missing_information | premium field not found | null |
| MISSING_COPAYMENT_003 | missing_information | no co-payment field and no co_payment clause | null |
| MISSING_DEDUCTIBLE_004 | missing_information | no deductible field/entity | null |
| MISSING_WAITING_005 | missing_information | no waiting entity/label | null |
| MISSING_SCHEDULE_006 | missing_information | <3 structured fields found overall | null |

## Statuses and evidence classes

Rule executions are audit-logged for **every** rule (Step 6 §5):
`matched · not_matched · insufficient_evidence · requires_review ·
conflicting_evidence`. ML low-confidence on the supporting clause
(`review_required`) routes a match to `requires_review`. Evidence status:
`explicitly_stated` (verbatim entity/field), `not_found` (missing-info
rules). `not_matched` rows carry the explicit reason *"NOT proof the
condition is absent"* — a missing finding is never reported as a policy
having no such restriction.

## Scope discipline (examples)

- Co-payment scope is never generalized beyond its clause ("as stated in
  the clause only"); age conditions are recorded only when an AGE entity
  is in the same clause.
- Waiting-period applicability is recorded per clause (initial / PED /
  disease-specific); different scopes are legitimately different values
  and are not flagged as conflicts.
- Schedule-vs-wording sum insured mismatch is a *conflict for review*,
  not an override.
