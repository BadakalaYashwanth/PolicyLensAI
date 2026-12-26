"""Rule 7: Sub-limits — disease/procedure-specific caps, verbatim."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import first_entity_value, money_value_in_text, ref, status_for


def sublimit(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("sub_limit"):
        value = first_entity_value(cc, "MONEY", "COVERAGE_LIMIT") or money_value_in_text(cc.text)
        if not value:
            continue
        disease = first_entity_value(cc, "DISEASE")
        results.append(
            RuleResult(
                rule_id="SUBLIMIT_001",
                category="sub_limit",
                status=status_for(cc),
                title="Sub-limit stated in policy",
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "cap": value,
                    "disease_or_treatment": disease,
                },
                statement=(
                    f"The policy states a sub-limit of {value}"
                    + (f" for {disease}" if disease else "")
                    + "."
                ),
            )
        )
    return results
