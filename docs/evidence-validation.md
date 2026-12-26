# Evidence Validation (Step 6 §7)

`insurance_analysis/evidence_validator.py` runs on every rule result
**before** explanation generation. Outcomes are stored on each finding
(`validation_status` + `validation_reasons` in confidence metadata).

## Checks performed

1. Referenced clause exists in the stored extraction for this analysis.
2. Page number within the document's extracted page range.
3. Supporting excerpt is a verbatim substring of the stored
   `original_text` (constructed from it, then re-verified).
4. ML confidence: supporting clause flagged `review_required`
   ⇒ finding downgraded and routed to human review.
5. Exceptions: RAG `related()` clauses labelled exclusion/limitation and
   `Clause X.Y` cross-references are retrieved, attached to the finding's
   evidence list (relation `exception_or_related`), and noted in reasons.
6. Conflicts: clauses involved in a detected conflict mark the finding
   `conflicting`.
7. Missing-information findings (no clause): honestly `not_found`,
   always `requires_human_review` — never presented as confirmed absence.

## Statuses

| Status | Meaning |
|---|---|
| `verified_excerpt` | Clause/page/excerpt verified; ML confident |
| `partially_supported` | Excerpt verified but ML low-confidence or exception context present |
| `unsupported` | Clause/page/excerpt check failed — stored with explicit insufficient-evidence explanation, `explanation_method=none_insufficient_evidence`, never as a policy fact |
| `conflicting` | Supporting clause participates in a detected conflict |
| `requires_human_review` | Missing-information findings and other unverifiable items |

Measured on the Step 6 test fixtures (101 findings across all test
policies): verified_excerpt 56, conflicting 4, requires_human_review 41
(all missing-information by design), **unsupported 0** — i.e. 100% of
evidence-backed findings were at least excerpt-verifiable, and no finding
was presented as fact without stored evidence. Human-review rate overall:
45/101 (44.6%), dominated by honest "not located" gap findings.
