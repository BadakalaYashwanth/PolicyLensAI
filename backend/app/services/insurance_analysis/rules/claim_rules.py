"""Rule 8: Claim conditions and deadlines."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import ref, status_for


def claim_conditions(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("claim_condition"):
        results.append(
            RuleResult(
                rule_id="CLAIM_001",
                category="claim_condition",
                status=status_for(cc),
                title="Claim condition stated in policy",
                extracted_value=None,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={"labels": cc.labels},
                statement="The policy states a condition that applies to claims, as described in this clause.",
            )
        )
    return results


def claim_deadlines(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc, ent in ctx.all_entities("CLAIM_DEADLINE"):
        value = ent.get("value")
        results.append(
            RuleResult(
                rule_id="CLAIM_002",
                category="claim_condition",
                status=status_for(cc),
                title="Claim deadline stated in policy",
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={"labels": cc.labels, "deadline": value},
                statement=f"The policy states a claim-related time limit of {value}.",
            )
        )
    return results
