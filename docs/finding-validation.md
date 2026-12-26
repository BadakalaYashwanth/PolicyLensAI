# Finding Validation — Presentation Layer (Step 7 §7)

Step 7 reuses the Step 6 evidence validator's verdicts rather than
re-validating from scratch: the presentation builder maps
`InsuranceFinding.validation_status` to display statuses and enforces
the display rules below before any Pro/Con/Question row is created.

## Status mapping

| Step 6 | Step 7 display |
|---|---|
| verified_excerpt | verified |
| partially_supported | partially_supported |
| requires_human_review | requires_review |
| conflicting | conflicting |
| unsupported | **excluded from Pros/Cons/Questions** (diagnostics only; counted in builder logs) |

## Pre-display checks (builder)

1. Finding exists in `insurance_findings` for this analysis (rows are
   read from DB, never synthesized in the builder).
2. Document/analysis match: builder is invoked per (document, analysis)
   and rows are scoped by `analysis_id`.
3. Clause/page references carried verbatim from Step 6 (validator already
   proved excerpt ⊆ stored original text and page in range).
4. Exceptions preserved: Step 6 evidence refs (incl. retrieved
   exception relations) are copied into `extra.evidence`.
5. Missing information: `not_found` findings never become Cons; they
   become Questions marked requires_review.
6. Conflicts considered: conflicting findings display the conflicting
   chip and generate a high-priority clarification question.
7. Explanations bounded by evidence: builder templates interpolate only
   verbatim `extracted_value`s; the Step 6 explainer guard (numeric
   grounding) already applied upstream.

Unit test `test_unsupported_excluded_from_presentation` inserts a
fabricated unsupported finding and proves it never reaches
`analysis_findings`.
