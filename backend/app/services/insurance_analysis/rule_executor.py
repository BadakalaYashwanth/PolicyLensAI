"""Rule execution (Step 6 §5): run every registered rule, record audit rows."""

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rule_registry import RuleResult, all_rules


def execute_rules(ctx: AnalysisContext) -> tuple[list[RuleResult], list[dict]]:
    """Returns (matched/insufficient results, execution audit dicts)."""
    # Importing the rules package registers all rules exactly once.
    from app.services.insurance_analysis import rules as _rules_pkg  # noqa: F401

    results: list[RuleResult] = []
    executions: list[dict] = []
    for rule_def in all_rules():
        try:
            matched = rule_def.evaluate(ctx)
        except Exception:  # noqa: BLE001 - a broken rule must not kill the engine
            executions.append({
                "rule_id": rule_def.rule_id,
                "category": rule_def.category,
                "status": "insufficient_evidence",
                "extracted_value": None,
                "clause_id": None,
                "page_number": None,
                "evidence_status": None,
                "detail": {"error": "rule raised an exception"},
            })
            continue
        if matched:
            results.extend(matched)
            for r in matched:
                executions.append({
                    "rule_id": r.rule_id,
                    "category": r.category,
                    "status": r.status,
                    "extracted_value": r.extracted_value,
                    "clause_id": r.clause_id,
                    "page_number": r.page_number,
                    "evidence_status": r.evidence_status,
                    "detail": r.detail or {},
                })
        else:
            executions.append({
                "rule_id": rule_def.rule_id,
                "category": rule_def.category,
                "status": "not_matched",
                "extracted_value": None,
                "clause_id": None,
                "page_number": None,
                "evidence_status": "not_found",
                "detail": {
                    "reason": "no clause/field satisfied this rule; this is NOT proof the condition is absent"
                },
            })
    return results, executions
