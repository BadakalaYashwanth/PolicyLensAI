"""Rule 2: Exclusions — explicit exclusion clauses, wording preserved."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import excerpt_of, first_entity_value, ref, status_for


def exclusion(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc in ctx.with_label("exclusion"):
        disease = first_entity_value(cc, "DISEASE")
        results.append(
            RuleResult(
                rule_id="EXCLUSION_001",
                category="exclusion",
                status=status_for(cc),
                title="Exclusion stated in policy",
                extracted_value=disease,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "top_probability": cc.label_probs.get("exclusion"),
                    "disease": disease,
                    "full_excerpt": excerpt_of(cc, limit=1200),
                },
                statement=(
                    f"The policy excludes{f' {disease}' if disease else ' the matters described'}: "
                    f"“{excerpt_of(cc, limit=300)}”"
                ),
            )
        )
    return results
