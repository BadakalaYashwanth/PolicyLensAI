"""Rule 1: Coverage — explicitly stated coverage conditions only.

A finding is created per coverage-labelled clause. A general benefits
heading alone never creates a coverage conclusion beyond what the clause
text itself states; the statement quotes the clause's own wording scope.
"""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import first_entity_value, ref, status_for


def coverage_clause(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("coverage"):
        value = first_entity_value(cc, "COVERAGE_LIMIT")
        results.append(
            RuleResult(
                rule_id="COVERAGE_001",
                category="coverage",
                status=status_for(cc),
                title="Coverage stated in policy",
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "top_probability": cc.label_probs.get("coverage"),
                    "limit_entity": value,
                },
                statement="The policy clause states coverage" + (f" with a limit of {value}" if value else "") + ".",
            )
        )
    return results
