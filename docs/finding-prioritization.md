# Finding Prioritization (Step 7 §6)

Transparent, documented matrix in `presentation.prioritize()` — a pure
function of **category + validation status + whether a specific value is
stated**. ML probability is not an input and cannot become an impact
score. There is no universal policy rating anywhere in Step 7.

| Priority | When |
|---|---|
| high | Conflicting findings (clarification before conclusions); missing-information gaps that block understanding (sum insured, waiting period, schedule); verified `exclusion`, `waiting_period`, `co_payment`, `deductible` (can directly determine whether/how much is paid) |
| medium | `room_rent_limit`, `sub_limit`, `claim_condition`, `limitation`; less-central missing items (premium amount, co-payment/deductible presence); partially-supported items |
| low | Informational benefits/restrictions with explicit evidence and no stated value at stake (e.g. plain coverage statements) |

Every prioritized row stores `extra.priority` + `extra.priority_reasons`
(the human-readable *why*), so ordering is auditable in the UI and API.
Uncertain/conflicting items are pushed **up** for clarification rather
than presented definitively — the opposite of hiding uncertainty.
Scores are ordinals for triage only; they are never summed into a policy
grade.
