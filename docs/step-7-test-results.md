# Step 7 Test Results

## Backend pytest — 64 passed (58 prior + 6 new)

New `tests/test_step7.py`:
- Priority matrix unit test (ML confidence is not an input).
- Rich fictional policy (2 pages): Pros ≥1 all evidence-backed; Cons
  contain every expected value in explanations (30 days, 24 months, 20%,
  Rs.5,000, Rs.3,000) and categories {waiting_period, co_payment,
  deductible, room_rent_limit, exclusion}; missing-info absent from Cons;
  Questions linked to real findings with priorities, deduplicated;
  existing `/documents/{id}/analysis` payload populated; overview exact.
- Finding detail + evidence endpoints: excerpt ⊆ original clause text,
  page matches; unknown finding ⇒ 404.
- Thin policy: **0 Cons**, Questions cover sum insured + waiting period.
- Conflict policy: conflicting Cons present; high-priority conflict
  Question present.
- Unsupported exclusion: fabricated unsupported InsuranceFinding inserted
  directly ⇒ builder excludes it (count asserted, row absent).
- Feedback: create 201, invalid type 422, list works, all endpoints 404
  for a second user.

Two older tests updated to the Step 7 contract (they previously asserted
the pre-Step-6 "findings empty" boundary): they now assert every
pro/con is evidence-backed with a non-unsupported validation status.

## Measured quality on fixtures (asserted, not invented)

| Metric | Rich fixture |
|---|---|
| Pro/Con slot recall (stated values found) | 5/5 restriction values present in Cons |
| Unsupported presentation rate | 0 (builder excludes; unit-proven) |
| Evidence support | Every pro/con has page + verbatim excerpt (validator-proven upstream) |
| Question linkage | 100% of questions carry a real `related_finding_id`; duplicates suppressed by text |
| Page accuracy | Finding pages match fixture pages (asserted in tests) |

## Browser E2E — 16/16 (screenshots 30–33)

Register → upload real pipeline PDF → analysis page shows overview,
Pros, Cons (30 days/20%/Rs.5,000), priorities, no unsupported-as-fact;
evidence expand + "Open this page in the document" deep-link lands on
extraction review; feedback "Thanks" state; Copy-All questions works
with clipboard permission granted (fallback message verified in the
first run without permission: honest error text path).

## Known test limits

Fixtures are templated fictional policies; metrics describe these
fixtures, not real-world policies. Frontend E2E ran at desktop viewport
1366×900 (responsive classes inherited from Step 2).
