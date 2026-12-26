# Cons Generation (Step 7 §4)

## Inclusion rule

A finding becomes a Con when category ∈ {`exclusion`, `waiting_period`,
`co_payment`, `deductible`, `room_rent_limit`, `sub_limit`,
`claim_condition`, `limitation`} and validation ≠ `unsupported`.
**Missing-information findings are never Cons** (§4/§5): absence of
evidence becomes a Question, not a limitation.

## Wording discipline

`importance` (potential impact) uses fixed per-category templates that
explain what the restriction *means* without labelling it harmful and
without computing claim amounts, e.g. co-payment:

> "You may need to bear this share of each applicable eligible claim
> amount yourself, subject to the policy wording and other applicable
> conditions. The policy will pay only the remaining share."

Waiting-period impacts note the period generally blocks payment for the
affected treatment and that exceptions must be checked; room-rent
impacts say amounts *may* be reduced (proportionately in some policies)
per the clause. No claim-approval predictions, no universal harm labels,
no invented thresholds.

## Fields per Con

title/category, evidence-derived explanation, potential-impact text,
applicable conditions from Step 6 rule detail (e.g. co-payment age
condition when stated), supporting excerpt + page + clause reference,
priority + reasons, mapped validation status (`conflicting` items are
shown marked conflicting and always generate a clarification Question).
