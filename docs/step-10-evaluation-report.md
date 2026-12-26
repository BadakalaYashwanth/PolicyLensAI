# Step 10 — Evaluation Report

Measured live against the running stack with the fictional
`/tmp/pltest/step8-policy.pdf` fixture via `backend/eval_step10.py`
(8 sequential generations + downloads, text-verified with PyMuPDF).

## Metrics

| Metric | Measured |
|---|---|
| Generation attempts | 8 (4 full, 4 executive) |
| Success rate | 8/8 = **1.00** |
| Time-to-ready (create → ready, incl. polling granularity 0.5s) | mean **0.64s**, p95 **0.65s** (server-side render+save logged at 226–440ms) |
| Download success | 8/8 HTTP 200, `application/pdf` |
| Section completeness (full) | 11/11 sections in all 4 full reports |
| Section completeness (executive) | 6/6 required sections; 0 forbidden sections (no evidence appendix / conditions detail) |
| Evidence accuracy | Original page references present in all reports; excerpts are the saved `supporting_excerpt` strings verbatim |
| Missing-info honesty | "Not found in uploaded document" rendered for absent overview fields (e.g. policy type/number/period in the fixture) |
| Disclaimer | "legally binding insurance advice" limitation present in all reports |
| Page counts | full = 10 pages, executive = 7 pages (2-page source policy) |

## Defects found & fixed during evaluation

1. **Clause-UUID leak (visual QA)**: Step 7 presentation rows store the
   source clause UUID as `clause_reference`; it rendered in finding
   meta lines. Fixed in `reporting/data.py` — only human-readable
   references render. Post-fix scan: UUIDs appear only as the deliberate
   Report ID / Analysis reference on the cover and closing line.
2. **Unsplittable evidence table (unit test)**: a single evidence row
   taller than the frame raised ReportLab `LayoutError`. Fixed by
   rendering the appendix as blocks and long excerpts (>900 chars) as
   page-splittable paragraphs. Covered by
   `test_renderer_long_clauses_special_chars_and_empty_fields`.
3. **Page template never engaged (unit test)**: body pages initially
   rendered in the cover frame. Fixed with `NextPageTemplate("body")`.

## Notes

- Executive-summary bullets repeat short Step 7 titles verbatim
  (e.g. two "Coverage stated in policy" pros). This is faithful to the
  saved presentation data; improving Step 7 titles is out of Step 10 scope.
- Timings are for a 2-page fixture on the dev sandbox; large policies
  scale linearly with finding count (evidence capped at 50 excerpts).
