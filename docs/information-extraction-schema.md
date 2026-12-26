# Information Extraction Schema — PolicyLens AI (Step 4)

Deterministic label/regex rules over segmented clauses
(`information_extractor.py`). No LLM, no inference from absence.

## Field catalogue (36 core fields, always represented)
Policy: insurer, policy_name, policy_number, policy_type, policyholder_name,
insured_members, policy_start_date, policy_end_date, premium_amount,
sum_insured, policy_term, renewal_information.
Coverage: hospitalization_coverage, pre_hospitalization_coverage,
post_hospitalization_coverage, daycare_procedures, ambulance_coverage,
maternity_coverage, newborn_coverage, additional_benefits.
Restrictions: initial_waiting_period, pre_existing_waiting_period,
specific_disease_waiting_periods, copayment_percentage, deductible_amount,
room_rent_limit, icu_limit, disease_sub_limits, **exclusions** (one row per
exclusion clause).
Claims: claim_notification_requirements, required_documents,
cashless_conditions, reimbursement_conditions, claim_submission_deadline,
grievance_contact.

## Per-field record (`extracted_fields`)
`field_name, value, data_type, original_text` (supporting clause excerpt),
`page_number, clause_id, extraction_method` (label_regex / keyword_snippet /
targeted_pattern), `confidence` (null — deterministic rules carry no
calibrated probability), `validation_status`:
`extracted` | `needs_review` (conflicting distinct values found) |
`not_found` (value=NULL — explicit absence, never a guessed claim).

## Rule notes / hard-won details
- Bare word "Insurer" is **not** a label (sentence-internal matches corrupt
  captures); degenerate captures ("·", ".") are rejected.
- Label lines become their own clauses during segmentation so captures stop
  at clause boundaries.
- Amounts accept ₹/Rs./INR forms; filler ("deductible **of** Rs.5,000") allowed.
- Coverage/claims fields store the supporting clause snippet as the value
  (evidence-first), not a synthesized yes/no — except where a crisp scalar
  (amount/date/percent) is explicitly present.
- Overview mapping for the existing results API:
  insurer/policy_name/policy_type/premium_amount→premium/sum_insured,
  start+end→policy_period, waiting snippets, copayment_percentage→copayment;
  important_conditions stays null until later analysis steps.

## Tables (`extracted_tables`)
PyMuPDF `find_tables`: headers (first row), rows, page, original pipe-joined
text. Ragged structures → `needs_review` and are **never** promoted to fields.
