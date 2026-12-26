# Pros Generation (Step 7 §3)

`app/services/presentation.py::build_presentation` maps Step 6
`InsuranceFinding` rows (detail: `docs/finding-schema.md`) into Step 3
`AnalysisFinding` rows with `kind="pro"`, reusing the existing table and
the existing `/documents/{id}/analysis` endpoint — no duplicate storage.

## Inclusion rule

A finding becomes a Pro only when **all** hold:
- category ∈ {`coverage`, `benefit`};
- evidence_status ≠ `not_found` (explicit clause text exists);
- validation_status ≠ `unsupported` (Step 6 validator verdict).

Categories are never created from headings alone: the underlying rule
(COVERAGE_001) fires per coverage-labelled clause with its own excerpt.

## Fields per Pro

title/category from the Step 6 finding; `explanation` = Step 6 summary
(evidence-derived); `importance` = why-it-may-be-useful template +
honest condition note: when the same policy also has restriction
findings, the Pro's `extra.related_restrictions` lists them and the
importance text states restrictions may also apply — a conditional
benefit is never described as universally available. Supporting excerpt,
page number and clause reference are carried verbatim; `extra` holds
priority (+reasons), mapped validation status, evidence refs, model
version. ML confidence is stored as `confidence=None` in the
presentation row — never displayed as a score.
