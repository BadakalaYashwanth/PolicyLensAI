"""Rule 4: Co-payment — percentage + its stated scope only."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import first_entity_value, percent_value_in_text, ref, status_for


def copayment(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("co_payment"):
        pct = first_entity_value(cc, "PERCENTAGE") or percent_value_in_text(cc.text)
        if not pct:
            continue  # never emit "co-payment of None" (Step 15 defect D-fix)
        age = first_entity_value(cc, "AGE")
        results.append(
            RuleResult(
                rule_id="COPAYMENT_001",
                category="co_payment",
                status=status_for(cc),
                title="Co-payment stated in policy",
                extracted_value=pct,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "percentage": pct,
                    "age_condition": age,  # null unless the clause states one
                    "scope": "as stated in the clause only",
                },
                statement=f"The policy states a co-payment of {pct}" + (f" with an age condition of {age}" if age else "") + ", as described in this clause.",
            )
        )
    return results
