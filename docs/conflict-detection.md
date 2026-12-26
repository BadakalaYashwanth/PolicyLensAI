# Conflict Detection (Step 6 §11)

`insurance_analysis/conflict_detector.py` inspects the same structured
context as the rules and records potential contradictions for human
review. **Nothing is auto-resolved** and no contractual precedence is
assumed; every conflict is `resolution_status=open`,
`requires_review=true`, with verbatim related evidence attached.

## Detectors

| Type | Severity | Logic |
|---|---|---|
| `waiting_period_values_differ` | medium | ≥2 distinct *generic* waiting values. Pre-existing and disease-specific values are legitimately different scopes and excluded (verified by test: 30 days initial + 24 months PED ⇒ no conflict) |
| `coverage_vs_exclusion_same_condition` | high | Same DISEASE entity appears in a coverage-labelled clause and an exclusion-labelled clause |
| `sum_insured_field_vs_clause_limit` | medium | Schedule `sum_insured` field disagrees with all COVERAGE_LIMIT clause entities (single-comparison guard avoids sub-limit noise) |
| `copayment_values_differ` | medium | ≥2 distinct PERCENTAGE values across co-payment clauses (may be member/age tiers — flagged, not judged) |

## Downstream effects

- Findings whose supporting clause participates in a conflict get
  `validation_status=conflicting` and `requires_review=true`.
- The inspection UI lists conflicts with severity and description above
  the findings, stating plainly that the engine does not decide which
  statement wins.
- Step 7 must surface conflicts alongside any Pro/Con that touches them;
  a conflicted item must never be presented as settled.

## Measured behaviour (test fixtures)

Conflict fixture policy (30 vs 60 days generic waiting; cataract both
covered and excluded) ⇒ both conflict types detected, related evidence
attached, findings on those clauses marked conflicting. Rich fixture
(30 days initial + 24 months PED) ⇒ **no** false waiting conflict.
