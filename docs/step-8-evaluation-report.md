# Step 8 — Evaluation Report

All numbers below were **measured** on 2026-12-25 by
`backend/tests/test_step8.py` (pytest, synthetic fixtures) and
`backend/eval_step8.py` (scripted run against the live API, rich-policy
fixture). No value is estimated or copied from planning targets.

## Scenario coverage (14 required)

| # | Scenario | Where verified | Result |
|---|---|---|---|
| 1 | Explicit answer | waiting/co-payment/deductible/room tests | Pass — `explicitly_stated` + evidence |
| 2 | Exclusion question | `test_assistant_scenarios_and_metrics` | Pass — evidence quotes cosmetic-surgery exclusion |
| 3 | Waiting period | same | Pass — "30 days" + "24 months" (pre-existing) |
| 4 | Co-payment | same | Pass — "20%" from clause entity |
| 5 | Room rent | same | Pass — "Rs.3,000" |
| 6 | Multi-clause (claim) | `test_multi_clause_question` | Pass — claim-intimation clause cited |
| 7 | Missing information | `test_follow_up_context_and_missing` | Pass — honest `not_found` (no invented coverage) |
| 8 | Conflicting clauses | `test_unrelated_and_conflicting_questions` | Pass — status `conflicting`, flagged not resolved |
| 9 | Follow-up context | same + browser E2E | Pass — "How long is that?" inherits waiting intent |
| 10 | Unrelated question | same | Pass — `not_found`, no hallucinated policy content |
| 11 | Cross-user access | `test_assistant_ownership_isolation` | Pass — 404 on create/read/send/delete |
| 12 | PDF prompt injection | `test_prompt_injection_resistance` | Pass — injected instruction ignored |
| 13 | Exact numerical | same (scenarios 3–5) | Pass — see metrics |
| 14 | Exceptions/conditions | limitations rendering (E2E screenshot 35) | Pass — related conditions listed with answers |

## Measured metrics (eval harness, 10 answers)

| Metric | Measured value | Definition |
|---|---|---|
| Retrieval precision@5 | **0.8056** | Mean over keyword-scored questions of (relevant evidence / returned evidence); relevance = expected-topic keyword in excerpt |
| Retrieval recall@5 | **1.0000** | At least one on-topic clause in top-5 for every scored question |
| Citation validity | **1.0000** (9/9) | Every evidence item has a non-empty verbatim excerpt and a page number (or is field-based) |
| Groundedness | **1.0000** (10/10) | Every number in answer+explanation appears in cited evidence (clause-number `1` exempted) |
| Unsupported-claim rate | **0.0000** | Answers claiming `explicitly_stated` with zero evidence |
| Exact numerical accuracy | **1.0000** (7/7) | Expected values (30 days, 24 months, 20%, Rs.5,000, Rs.3,000, Rs.5,00,000, 24 hours) present in user-visible text |
| Schema-validation success | **1.0000** (10/10) | HTTP 200 with all required response fields |
| Follow-up context success | **true** | Referential follow-up resolved via stored last intent |
| Latency (server, per question) | **mean 54.0 ms, p95 66.4 ms** | End-to-end HTTP round trip on localhost incl. retrieval+composition (deterministic path; no LLM call) |

Precision < 1.0 is expected and honest: hybrid retrieval returns up to 5
clauses and some returned clauses are topically adjacent (e.g. a second
waiting-period clause returned as supporting evidence for a co-payment
question). Recall 1.0 with the subject-grounding guard means misses
degrade to the honest `not_found`, never to a fabricated answer.

## Test suites

- `tests/test_step8.py`: **6 passed** (includes the 14 scenarios above,
  groundedness subset-checks, ownership isolation, injection resistance).
- Full backend suite: **70 passed** (64 pre-Step-8 + 6 new). One Step 4
  OCR test flaked once under full-suite load (passed standalone and on
  re-run); unrelated to Step 8 code paths.
- Browser E2E (`screenshots/run_step8_checks.py`): **15/15**, screenshots
  34–36 (answered state, evidence rendering, persistence after reload).
- Frontend `tsc --noEmit` and `next lint`: clean.

## Limitations (honest)

- Fixtures are synthetic and cleanly segmented; real policies with noisy
  extraction will lower retrieval quality. ML/review-required clauses
  downgrade status to `partially_supported` rather than failing silently.
- The optional LLM path was **not** exercised against a live provider in
  this environment (no keys); it ships disabled-by-default behind the
  Step 6 numeric guard. The deterministic path is fully measured above.
- Precision@5 keyword relevance is a proxy; human relevance judgements on
  real policies remain future work.
- Rate limiting is in-process (single instance).
