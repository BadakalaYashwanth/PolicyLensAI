# ML Model Limitations (Step 5)

Read this before trusting any Step 5 number. The model is a **triage aid
trained on fictional synthetic text**, not a policy-understanding system.

## Data limitations

- **Synthetic only.** 838 hand-authored templated clauses. Real insurer
  wording, scanned/OCR text, tables, endorsements and cross-references
  will degrade performance below the reported test figures
  (macro-F1 0.87, and that was on held-out *templates*).
- **Recall gaps on unseen phrasing.** On test, critical-label recall:
  deductible 0.65, co-payment 0.69, coverage 0.81, waiting_period 0.81,
  exclusion 0.88. Absence of a predicted label does **not** mean the
  clause has no such content.
- No calendar-date entities in training data; `DATE` extraction is
  regex-only and only unit-tested. `AGE` has 13 training spans.
- Template balance reflects author choices, not market prevalence.

## Model limitations

- TF-IDF linear model: no semantic understanding beyond n-gram patterns.
  Paraphrases with novel vocabulary are missed (by omission — precision
  stayed 1.0 on test, but that will not hold indefinitely on real text).
- Probabilities are calibration-approximate ranking scores (validation
  ECE 0.025). They are **not** correctness guarantees and **not** a risk
  or quality score. The 0.30 review threshold is derived from this
  validation set only.
- Transformer models were not evaluated (small templated dataset;
  multi-GB torch footprint for CPU inference). The artifact-loading
  design allows a future swap without API changes.
- No training from scratch, no LLM anywhere in Step 5.

## Entity extraction limitations

- Deterministic regex/context rules, not learned NER. Exact-span match
  0.81 on test; strict type+span F1 0.745.
- Weakest boundary: `MONEY` vs `COVERAGE_LIMIT` vs `DEDUCTIBLE` typing
  (F1 0.55–0.69). Sentence-role ambiguity is irreducible for pure rules.
- Currency formats beyond ₹/Rs./INR, lakh/crore words ("five lakh"), and
  ranges ("Rs.5,000–Rs.10,000") are not handled.
- Disease coverage is a fixed lexicon; unlisted conditions are missed.

## Restriction detection limitations

- Identification only. `is_restriction` means "a restriction-type label
  or entity was detected", nothing more. It is not a severity judgement,
  not a score, and not comparable across policies.
- Inherits classifier recall gaps: a restriction written in novel words
  may not be flagged. The full clause list is always shown regardless.

## Operational limitations

- Inference is in-process CPU sklearn; fine for current clause volumes,
  not a scaling story (move to a worker before large/batch workloads).
- Prediction rows are replaced on re-run for the same analysis attempt
  (idempotent); cross-attempt history lives in other attempts' rows.
- The model has not been evaluated on OCR output, multilingual policies,
  or non-health lines of insurance. Do not generalize claims beyond
  fictional English health-policy clause text without new evaluation.
