# ML Annotation Guidelines (Step 5)

These rules governed the hand-authored dataset and are the contract for any
future human annotation. Schema version: **1.0.0** (15 labels, 10 entity types).

## Clause classification (multi-label)

1. **Label every concept the clause genuinely expresses.** If a clause both
   grants cover and imposes a waiting period, apply both `coverage` and
   `waiting_period`. Never force a single label.
2. **Labels describe what the clause says, not whether it is good or bad.**
   There is no severity, quality, or risk judgement in annotation.
3. **Negation and exceptions stay part of the clause** and usually create an
   `exclusion`/`limitation` label: "X is not covered unless…" is both the
   covered concept and an exclusion.
4. Definitions (what a term means) → `definition`, even when the defined
   term relates to money or benefits.
5. Money-duration mechanics: amount the insured pays per claim → `deductible`;
   share of each claim → `co_payment`; per-day room charge cap →
   `room_rent_limit`; treatment-specific cap → `sub_limit`; overall insured
   amount → `coverage`.
6. Administrative lifecycle only: renewal → `renewal`; termination by either
   side → `cancellation`; amount payable by the insured for cover → `premium`.
7. `other` only when no other label genuinely applies (greetings,
   jurisdiction boilerplate). Do not pad `other`.
8. When torn between two labels, prefer adding the second genuine concept
   over dropping it — multi-label is the default, not the exception.

## Entity annotation

1. Annotate the **exact substring** in the clause text (`start`/`end` are
   0-based character offsets; `value` must equal `text[start:end]`).
2. Money typing by role in the sentence, not by format alone:
   overall insured amount / maximum payable → `COVERAGE_LIMIT`;
   deductible amount → `DEDUCTIBLE`; anything else monetary → `MONEY`.
3. Durations: time before benefits begin → `WAITING_PERIOD`; time by which
   the insured must act → `CLAIM_DEADLINE`; all other spans → `DURATION`.
4. Diseases/conditions are annotated as the full noun phrase
   ("gall bladder stones", not "gall bladder").
5. Ages include the unit ("65 years"), not the word "age".
6. Percentages keep the `%` sign. Dates keep their written form; never
   normalize or invent a canonical date.
7. Do not annotate numbers that are clause numbers, page numbers, or years
   inside policy numbers.

## Review status

Every record requires `review_status` ∈ {`verified`, `needs_review`}.
The Step 5 synthetic dataset is `verified` by construction (authored and
validator-checked, 0 errors). Any future real-world annotation must pass
dual review before reaching `verified`, and inter-annotator disagreements
are resolved by re-reading the clause, not by voting labels away.

## What annotators must never do

- Never copy text from real policies or websites (copyright/contract risk).
- Never convert a prediction into a label without reading the clause.
- Never remove negations, exceptions, amounts or conditions to make a
  clause "clearer".
- Never duplicate a record to balance classes; rebalance by writing new
  fictional examples and documenting the change.
