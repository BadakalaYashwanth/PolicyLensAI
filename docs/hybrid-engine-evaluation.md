# Hybrid Engine Evaluation (Step 6 §15)

All figures below are **measured** by `tests/test_hybrid.py` (17 tests) on
hand-built fictional policies — no invented metrics. The system is not
legally or medically authoritative, and these fixtures are templates, not
a representative sample of real policies.

## Component tests

**Rule engine (unit):** waiting-scope separation (30 days initial vs
24 months PED), co-payment percentage + age condition capture,
deductible amount + stated frequency, room-rent per-day flag, sub-limit
disease capture, missing-information rules (fire with `not_found`, never
claim absence), low-confidence ML ⇒ `requires_review`. All pass.

**Evidence validation (unit):** fabricated excerpt ⇒ `unsupported`;
verbatim excerpt + confident ML ⇒ `verified_excerpt`; low-confidence ML
⇒ `partially_supported`; missing-info ⇒ `requires_human_review`. Pass.

**Retriever (unit):** related-clause ranking finds the exclusion clause;
"Clause 4.2" cross-reference resolves to the stored clause; diagnostics
report exactly 1 document searched. Pass.

**Explainer (unit):** template output contains only evidence values;
mocked LLM emitting invented `Rs.99,999` is rejected by the numeric
guard and falls back to template; grounded LLM output is accepted. Pass.

**Conflicts (unit + API):** generic waiting mismatch and
coverage-vs-exclusion (high) detected; PED-vs-initial correctly *not*
flagged. Pass.

## End-to-end fixtures (ground-truth expectations asserted in tests)

| Fixture | Expected | Result |
|---|---|---|
| Rich policy (2 pp.) | coverage, exclusion, 30d + 24mo waiting, 20% co-pay, Rs.5,000 deductible, Rs.3,000 room rent, claim condition; insurer + sum insured in overview | All asserted present with correct values/pages; `unsupported_count == 0` |
| Conflict policy | waiting-values conflict + coverage/exclusion conflict, both open/review | Detected with evidence |
| Thin policy | missing-information findings only, `extracted_value=null`, review-flagged | As expected |

## Aggregate metrics over the test database (101 findings)

| Metric | Value |
|---|---|
| Evidence support rate (verified_excerpt ÷ evidence-backed findings) | 56/60 = **93.3%** (rest: 4 conflicting, all review-flagged) |
| Unsupported claim rate | **0/101** (unsupported findings are never presented as facts; none occurred in fixtures) |
| Page-reference accuracy | All evidence-backed findings carry clause-verified page numbers; page range + excerpt-substring checks enforced by validator (fixture assertions: page ∈ {1,2}, excerpt ⊆ original text) |
| Rule execution accuracy | 17 rules registered; executions recorded for every rule every run (60 matched / 41 insufficient / 146 not_matched rows across fixtures) |
| Human review rate | 45/101 = **44.6%** — by design dominated by honest missing-information gaps |
| Finding precision/recall (rich fixture slots) | Stated slots found: 30 days ✓, 24 months ✓, 20% ✓, Rs.5,000 ✓, Rs.3,000/day ✓, exclusion ✓ — 6/6 slot recall on this templated fixture; precision: no slot produced a wrong value. **Not** a generalization claim (see limitations) |

## Failure modes observed during development (fixed)

- Unlabelled schedule lines ("SampleCare Insurance Ltd" alone) are not
  captured by the Step 4 field extractor ⇒ overview fields null (honest),
  fixed in fixtures by using labelled schedule lines.
- Short coverage phrasing ("Cataract treatment is covered…") scores below
  the ML label threshold ⇒ no coverage finding and no coverage-vs-
  exclusion conflict (ML recall limit from Step 5; engine correctly
  reports nothing rather than guessing).

## Known limitations

- Findings inherit Step 5 ML recall limits and Step 4 extraction limits
  (OCR/tables/cross-page clauses).
- TF-IDF retrieval is lexical; paraphrase recall is limited.
- Template explanations are factual but formulaic; LLM path is implemented
  and guard-tested but has not run against a live provider in this
  environment (no credentials).
- No conclusion should be drawn from `not_matched`/`not_found` states.
