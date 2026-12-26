"""Rule 6: Room rent restrictions — limit + stated basis (per day etc.)."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import first_entity_value, money_value_in_text, ref, status_for


def room_rent(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("room_rent_limit"):
        value = first_entity_value(cc, "MONEY", "COVERAGE_LIMIT") or money_value_in_text(cc.text)
        if not value:
            continue
        per_day = "per day" in cc.text.lower()
        icu = "icu" in cc.text.lower() or "intensive" in cc.text.lower()
        proportionate = "proportionate" in cc.text.lower()
        results.append(
            RuleResult(
                rule_id="ROOM_RENT_001",
                category="room_rent_limit",
                status=status_for(cc),
                title="Room rent limit stated in policy",
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "per_day_basis": per_day,
                    "icu_mentioned": icu,
                    "proportionate_deduction_mentioned": proportionate,
                },
                statement=f"The policy states a room rent limit of {value}" + (" per day" if per_day else "") + ".",
            )
        )
    return results
