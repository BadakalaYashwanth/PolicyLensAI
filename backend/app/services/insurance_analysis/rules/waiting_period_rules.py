"""Rule 3: Waiting periods.

Values come from WAITING_PERIOD entities (verbatim). A DURATION entity in
a pre-existing-disease clause with a waiting_period label is also treated
as a stated waiting value (ML sometimes types it DURATION) — the verbatim
phrase is preserved either way. Applicability is never generalized beyond
the clause's own wording.
"""

from app.services.insurance_analysis.context import AnalysisContext, ClauseContext
from app.services.insurance_analysis.rule_registry import RuleResult
from app.services.insurance_analysis.rules.common import is_pre_existing, ref, status_for


def _waiting_value(cc: ClauseContext) -> str | None:
    ents = cc.entities_of_type("WAITING_PERIOD")
    if ents:
        return ents[0].get("value")
    if is_pre_existing(cc) and cc.has_label("waiting_period"):
        durs = cc.entities_of_type("DURATION")
        if durs:
            return durs[0].get("value")
    return None


def _make(ctx: AnalysisContext, rule_id: str, title: str, kind: str) -> list[RuleResult]:
    results = []
    for cc in ctx.clauses:
        value = _waiting_value(cc)
        if value is None:
            continue
        ped = is_pre_existing(cc)
        disease = cc.entities_of_type("DISEASE")
        disease_name = disease[0].get("value") if disease else None
        if kind == "ped" and not ped:
            continue
        if kind == "specific" and not (disease_name and not ped):
            continue
        if kind == "initial" and (ped or disease_name):
            continue
        results.append(
            RuleResult(
                rule_id=rule_id,
                category="waiting_period",
                status=status_for(cc),
                title=title,
                extracted_value=value,
                evidence_status="explicitly_stated",
                evidence=[ref(cc)],
                clause_id=cc.clause.id,
                page_number=cc.clause.page_number,
                requires_review=cc.review_required,
                detail={
                    "labels": cc.labels,
                    "pre_existing_context": ped,
                    "disease": disease_name,
                    "applicability": "as stated in the clause only",
                },
                statement=f"The policy states a waiting period of {value}" + (
                    f" in connection with: {disease_name}" if disease_name else ""
                ) + ".",
            )
        )
    return results


def initial_waiting(ctx: AnalysisContext) -> list[RuleResult]:
    return _make(ctx, "WAITING_INITIAL_001", "Initial waiting period", "initial")


def preexisting_waiting(ctx: AnalysisContext) -> list[RuleResult]:
    return _make(ctx, "WAITING_PREEXISTING_002", "Waiting period for pre-existing diseases", "ped")


def disease_waiting(ctx: AnalysisContext) -> list[RuleResult]:
    return _make(ctx, "WAITING_DISEASE_003", "Disease-specific waiting period", "specific")
