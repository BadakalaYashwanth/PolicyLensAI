# Step 10 — Report Format

Two report types share one renderer (`reporting/pdf.py`):

- **full** — all 11 sections below.
- **executive** — cover, executive summary, policy overview, pros,
  cons/restrictions, questions to ask, limitations/disclaimer.
  (Waiting-period, exclusions and conditions detail moves into the
  summary bullets; the evidence appendix is omitted.)

## Sections (full report)

1. **Cover** — PolicyLens AI branding, report type, Report ID, version,
   generation date, policy document name, analysis reference, and a
   one-line basis statement.
2. **Executive Summary** — deterministic derivation from saved findings:
   insurer/policy/document line, top-3 pros, top-3 cons (by saved
   priority), exclusion count, key waiting periods, high-priority
   conditions, open-conflict count when conflicts exist.
3. **Policy Overview** — table of insurer, policy name/type/number,
   sum insured, premium, policy period, and the saved waiting-period /
   co-payment / conditions summaries. Missing values render as
   "Not found in uploaded document".
4. **Pros** — presentation pros only, each with explanation, saved
   importance text, page/section/clause meta, evidence-status line and
   verbatim excerpt quote.
5. **Cons and Restrictions** — presentation cons with objective
   potential-impact text (saved importance wording). Framed neutrally:
   a restriction is not automatically harmful.
6. **Waiting Periods** — cons categorised `waiting_period`.
7. **Exclusions** — cons categorised `exclusion`; exceptions remain in
   the cited wording.
8. **Important Policy Conditions** — cons categorised `co_payment`,
   `deductible`, `room_rent_limit`, `sub_limit`, `claim_condition`,
   `icu_restriction`.
9. **Questions to Ask** — presentation questions (policy-specific,
   generated in Step 7 from actual restrictions/gaps), with priority.
10. **Supporting Evidence** — deduped verbatim excerpts with original
    PDF page numbers, section names and evidence statuses (first 50;
    truncation is disclosed in the report).
11. **Limitations and Disclaimer** — extraction-error caveat,
    not-found semantics, no claim-approval guarantee, and the explicit
    statement that PolicyLens AI does not provide legally binding
    insurance advice.

## Rendering rules

- A4, 18mm margins; deep-blue identity matching the web UI
  (`#14508C`/`#1B6AC9`).
- Headers: "PolicyLens AI" + short report id/version. Footers:
  confidentiality line + two-pass stamped "Page X of Y".
- DejaVu Sans registered for full Unicode (₹ in amounts); Helvetica
  fallback transliterates ₹ → "Rs. " (documented behaviour).
- Long excerpts (>900 chars) render as page-splittable paragraphs —
  a single table cell taller than the frame cannot split and would
  fail layout (fixed after a unit test exposed ReportLab LayoutError).
- Verified in tests: multi-page output, long-clause tail preservation,
  special characters, empty findings, page-number stamps.
