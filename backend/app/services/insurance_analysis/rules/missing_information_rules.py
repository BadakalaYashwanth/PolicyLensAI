"""Rule 9: Missing information.

A "not found" result means the item could not be located in the extracted
text/fields. It is NEVER evidence that the policy lacks the condition.
Evidence status is `not_found`; these results become information-gap
findings flagged for human review.
"""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult


def _missing(rule_id: str, title: str, statement: str) -> RuleResult:
    return RuleResult(
        rule_id=rule_id,
        category="missing_information",
        status="insufficient_evidence",
        title=title,
        extracted_value=None,
        evidence_status="not_found",
        evidence=[],
        clause_id=None,
        page_number=None,
        requires_review=True,
        detail={"basis": "not located in extracted fields/clauses"},
        statement=statement,
    )


def sum_insured_missing(ctx: AnalysisContext) -> list[RuleResult]:
    if ctx.field_found("sum_insured"):
        return []
    return [_missing(
        "MISSING_SUM_INSURED_001",
        "Sum insured not located",
        "The sum insured could not be located in the extracted policy text. This does not mean the policy has no sum insured — it may be in a schedule or format extraction did not capture.",
    )]


def premium_missing(ctx: AnalysisContext) -> list[RuleResult]:
    if ctx.field_found("premium_amount") or ctx.field_found("premium"):
        return []
    return [_missing(
        "MISSING_PREMIUM_002",
        "Premium not located",
        "The premium amount could not be located in the extracted policy text. It may appear in a schedule or format extraction did not capture.",
    )]


def copayment_missing(ctx: AnalysisContext) -> list[RuleResult]:
    if ctx.field_found("copayment") or ctx.with_label("co_payment"):
        return []
    return [_missing(
        "MISSING_COPAYMENT_003",
        "Co-payment information not located",
        "No co-payment condition could be located in the extracted text. This is not proof that no co-payment applies — check the policy schedule and wording directly.",
    )]


def deductible_missing(ctx: AnalysisContext) -> list[RuleResult]:
    if ctx.field_found("deductible") or ctx.all_entities("DEDUCTIBLE"):
        return []
    return [_missing(
        "MISSING_DEDUCTIBLE_004",
        "Deductible information not located",
        "No deductible could be located in the extracted text. This is not proof that no deductible applies — check the policy schedule and wording directly.",
    )]


def waiting_missing(ctx: AnalysisContext) -> list[RuleResult]:
    if ctx.all_entities("WAITING_PERIOD") or ctx.with_label("waiting_period"):
        return []
    return [_missing(
        "MISSING_WAITING_005",
        "Waiting period not located",
        "No waiting period could be located in the extracted text. Waiting periods are common in health policies, so verify this directly in the document.",
    )]


def schedule_missing(ctx: AnalysisContext) -> list[RuleResult]:
    found = sum(1 for f in ctx.fields.values() if f.value)
    if found >= 3:
        return []
    return [_missing(
        "MISSING_SCHEDULE_006",
        "Policy schedule information largely not located",
        "Very little structured schedule information (such as sum insured or premium) could be located in the extracted text. The document may be scanned, tabular, or incomplete — manual review is recommended.",
    )]
