"""Register all deterministic insurance rules (Step 6 §4)."""

from app.services.insurance_analysis.rule_registry import rule
from app.services.insurance_analysis.rules import (
    claim_rules,
    copayment_rules,
    coverage_rules,
    deductible_rules,
    exclusion_rules,
    missing_information_rules,
    room_rent_rules,
    sublimit_rules,
    waiting_period_rules,
)

rule("COVERAGE_001", "coverage", "Explicit coverage clause with optional limit")(coverage_rules.coverage_clause)
rule("EXCLUSION_001", "exclusion", "Explicit exclusion clause, wording preserved")(exclusion_rules.exclusion)
rule("WAITING_INITIAL_001", "waiting_period", "Initial/generic waiting period")(waiting_period_rules.initial_waiting)
rule("WAITING_PREEXISTING_002", "waiting_period", "Pre-existing disease waiting period")(waiting_period_rules.preexisting_waiting)
rule("WAITING_DISEASE_003", "waiting_period", "Disease-specific waiting period")(waiting_period_rules.disease_waiting)
rule("COPAYMENT_001", "co_payment", "Co-payment percentage with stated scope")(copayment_rules.copayment)
rule("DEDUCTIBLE_001", "deductible", "Deductible amount (frequency only if stated)")(deductible_rules.deductible)
rule("ROOM_RENT_001", "room_rent_limit", "Room rent limit incl. per-day/ICU/proportionate cues")(room_rent_rules.room_rent)
rule("SUBLIMIT_001", "sub_limit", "Disease/treatment sub-limit cap")(sublimit_rules.sublimit)
rule("CLAIM_001", "claim_condition", "Claim condition stated")(claim_rules.claim_conditions)
rule("CLAIM_002", "claim_condition", "Claim deadline stated")(claim_rules.claim_deadlines)
rule("MISSING_SUM_INSURED_001", "missing_information", "Sum insured not located")(missing_information_rules.sum_insured_missing)
rule("MISSING_PREMIUM_002", "missing_information", "Premium not located")(missing_information_rules.premium_missing)
rule("MISSING_COPAYMENT_003", "missing_information", "Co-payment not located")(missing_information_rules.copayment_missing)
rule("MISSING_DEDUCTIBLE_004", "missing_information", "Deductible not located")(missing_information_rules.deductible_missing)
rule("MISSING_WAITING_005", "missing_information", "Waiting period not located")(missing_information_rules.waiting_missing)
rule("MISSING_SCHEDULE_006", "missing_information", "Schedule largely not located")(missing_information_rules.schedule_missing)
