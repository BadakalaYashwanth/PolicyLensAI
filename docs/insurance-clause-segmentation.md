# Insurance Clause Segmentation — PolicyLens AI (Step 4)

Method: deterministic heuristics (`clause_segmenter.py`), no ML (Step 5).

## Boundaries
A new clause starts at:
- a numbered marker (`3.`, `3.2`, `Clause 3.2:`),
- a bullet line,
- a schedule-style `Label: value` line,
- a paragraph (blank-line) break inside unnumbered flow,
- a detected section heading (heading line itself is not clause text).

Continuation lines (wrapped sentences) are appended to the current clause.
**Sentences are never split**, so conditions with exceptions/negations stay
whole — verified: *"Expenses are not covered unless approved in writing by
the insurer"* is exactly one clause (page-referenced) in tests.
Sub-numbering parent is derived (`3.2.1` → parent `3.2`).

## Section detection (`section_detector.py`)
Heading-like lines (numbered / ALL-CAPS / Title-Case, short, no terminal
punctuation, **excluding `Label: value` schedule lines**) are classified into:
policy_schedule, definitions, coverage, benefits, exclusions,
waiting_periods, limitations, copayment, deductibles, sub_limits,
claim_procedures, renewal, cancellation, conditions, general_terms,
grievance_redressal — otherwise `unclassified`. Content before the first
heading is preserved in a `Preamble / Unclassified` section; unknown layouts
degrade to unclassified, never to dropped text.

## Preliminary clause categories (structural only — ML is Step 5)
Keyword rules map each clause to one of: coverage, exclusion,
waiting_period, benefit, limitation, claim_condition, definition, premium,
renewal, other (with section-category fallback). These labels are explicitly
preliminary and are not presented as ML confidence anywhere.

## Stored per clause
clause_number, parent_clause_number, category, **original_text**,
normalized_text, page_number, char_start/char_end (best-effort locate in the
page's normalized text; null when not found), section link, page link,
segmentation_method. Original wording is preserved for evidence checks in
later steps.

## Known limitations
- Multi-column layouts and heavily wrapped legal numbering can mis-split;
  schedule label-lines and mid-sentence colons are the main failure modes.
- Clause category is keyword-based (Step 5 ML classification refines it).
- Cross-page clauses are segmented per page (a clause continuing onto the
  next page becomes two page-anchored clauses sharing its number).
