"""Rule 5: Deductibles — amount verbatim; frequency only if stated."""

import re

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import ref, status_for

_FREQ_RE = re.compile(r"(per claim|each claim|every claim|per policy year|annually|per year)", re.I)


def deductible(ctx: AnalysisContext) -> list[RuleResult]:
    results = []
    for cc, ent in ctx.all_entities("DEDUCTIBLE"):
        value = ent.get("value")
        m = _FREQ_RE.search(cc.text)
        results.append(
            RuleResult(
                rule_id="DEDUCTIBLE_001",
                category="deductible",
                status=status_for(cc),
                title="Deductible stated in policy",
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "amount": value,
                    "frequency_stated": m.group(1).lower() if m else None,
                    "labels": cc.labels,
                },
                statement=f"The policy states a deductible of {value}" + (f" ({m.group(1).lower()})" if m else "") + ".",
            )
        )
    return results
