"""Conflict and ambiguity detection (Step 6 §11).

Conflicts are recorded for human review; nothing is auto-resolved and no
contractual precedence is assumed without an explicit basis.
"""

import re
from dataclasses import dataclass

from app.services.insurance_analysis.context import AnalysisContext
from app.services.insurance_analysis.rules.common import is_pre_existing
from app.services.insurance_analysis.rules.waiting_period_rules import _waiting_value


@dataclass
class ConflictDraft:
    conflict_type: str
    severity: str
    description: str
    related_evidence: list[dict]  # clause_id/page_number/excerpt/value


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def detect_conflicts(ctx: AnalysisContext) -> tuple[list[ConflictDraft], set[str]]:
    drafts: list[ConflictDraft] = []
    involved: set[str] = set()

    # 1. Generic waiting-period values disagree (different values for what
    #    appears to be the same generic waiting period). Pre-existing and
    #    disease-specific values are legitimately different, so excluded.
    generic: dict[str, list] = {}
    for cc in ctx.clauses:
        value = _waiting_value(cc)
        if value is None or is_pre_existing(cc):
            continue
        if cc.entities_of_type("DISEASE") and cc.has_label("waiting_period") and "initial" not in cc.text.lower():
            # disease-specific: legitimately different scope, skip
            if cc.entities_of_type("WAITING_PERIOD"):
                continue
        generic.setdefault(_norm(value), []).append((cc, value))
    if len(generic) >= 2:
        evidence = []
        for items in generic.values():
            for cc, value in items:
                evidence.append({
                    "clause_id": cc.clause.id,
                    "page_number": cc.clause.page_number,
                    "excerpt": cc.clause.original_text,
                    "value": value,
                })
                involved.add(cc.clause.id)
        values = sorted({v for items in generic.values() for _, v in items})
        drafts.append(ConflictDraft(
            conflict_type="waiting_period_values_differ",
            severity="medium",
            description=(
                "Different generic waiting-period values appear in the policy "
                f"({', '.join(values)}). They may apply to different situations, "
                "or one may prevail — this needs human review; no precedence is assumed."
            ),
            related_evidence=evidence,
        ))

    # 2. Same disease is both covered and excluded in different clauses.
    covered_diseases: dict[str, list] = {}
    excluded_diseases: dict[str, list] = {}
    for cc in ctx.clauses:
        for e in cc.entities_of_type("DISEASE"):
            key = _norm(e.get("value"))
            if cc.has_label("coverage"):
                covered_diseases.setdefault(key, []).append((cc, e.get("value")))
            if cc.has_label("exclusion"):
                excluded_diseases.setdefault(key, []).append((cc, e.get("value")))
    for key in sorted(set(covered_diseases) & set(excluded_diseases)):
        evidence = []
        for cc, value in covered_diseases[key] + excluded_diseases[key]:
            evidence.append({
                "clause_id": cc.clause.id,
                "page_number": cc.clause.page_number,
                "excerpt": cc.clause.original_text,
                "value": value,
            })
            involved.add(cc.clause.id)
        drafts.append(ConflictDraft(
            conflict_type="coverage_vs_exclusion_same_condition",
            severity="high",
            description=(
                f"'{covered_diseases[key][0][1]}' appears in both a coverage clause and an "
                "exclusion clause. The specific exclusion may qualify the general coverage "
                "(or vice versa) — requires human review; no precedence assumed."
            ),
            related_evidence=evidence,
        ))

    # 3. Schedule sum insured disagrees with a stated coverage limit.
    sum_insured = ctx.field_value("sum_insured")
    if sum_insured:
        mismatches = []
        for cc, e in ctx.all_entities("COVERAGE_LIMIT"):
            if _norm(e.get("value")) != _norm(sum_insured):
                mismatches.append((cc, e.get("value")))
        # Only flag when every coverage limit disagrees or there is exactly
        # one limit to compare (avoid noise from sub-limits typed broadly).
        if mismatches and len(mismatches) == len(ctx.all_entities("COVERAGE_LIMIT")):
            evidence = [{
                "clause_id": cc.clause.id,
                "page_number": cc.clause.page_number,
                "excerpt": cc.clause.original_text,
                "value": value,
            } for cc, value in mismatches]
            involved.update(cc.clause.id for cc, _ in mismatches)
            drafts.append(ConflictDraft(
                conflict_type="sum_insured_field_vs_clause_limit",
                severity="medium",
                description=(
                    f"The policy schedule sum insured ({sum_insured}) differs from coverage "
                    "limit(s) stated in clause wording. Verify which figure governs; "
                    "requires human review."
                ),
                related_evidence=evidence,
            ))

    # 4. Multiple different co-payment percentages in co-payment clauses.
    copay_values: dict[str, list] = {}
    for cc in ctx.with_label("co_payment"):
        for e in cc.entities_of_type("PERCENTAGE"):
            copay_values.setdefault(_norm(e.get("value")), []).append((cc, e.get("value")))
    if len(copay_values) >= 2:
        evidence = []
        for items in copay_values.values():
            for cc, value in items:
                evidence.append({
                    "clause_id": cc.clause.id,
                    "page_number": cc.clause.page_number,
                    "excerpt": cc.clause.original_text,
                    "value": value,
                })
                involved.add(cc.clause.id)
        values = sorted({v for items in copay_values.values() for _, v in items})
        drafts.append(ConflictDraft(
            conflict_type="copayment_values_differ",
            severity="medium",
            description=(
                f"Different co-payment percentages appear ({', '.join(values)}). They may "
                "apply to different members, ages or treatments — verify the intended "
                "scope; requires human review."
            ),
            related_evidence=evidence,
        ))

    return drafts, involved
