"""Pros / Cons / Questions presentation builder (Step 7).

Converts validated Step 6 InsuranceFinding rows into Step 3
AnalysisFinding rows (kind=pro/con/question) that the existing
`/documents/{id}/analysis` endpoint and Step 2 frontend already render.
No duplicate storage: one table, three kinds.

Rules (Step 7 §3-7):
- Pro: coverage/benefit categories with explicit evidence. Conditional
  benefits carry their conditions (related restrictions listed).
- Con: restriction categories. Missing information is NEVER a con.
  Unsupported findings are excluded from pros/cons entirely (diagnostic
  only, §7); conflicting findings are shown marked conflicting.
- Question: generated only from real findings — restrictions needing
  scope clarification, missing information, conflicts, low-confidence
  items. Never generic, never invented conditions.
- Priority is a transparent category/evidence matrix (see
  docs/finding-prioritization.md); ML confidence is never an impact score.
"""

import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.document import Document
from app.database.models.finding import AnalysisFinding
from app.database.models.insurance_finding import InsuranceFinding

logger = logging.getLogger("policylens.presentation")

PRO_CATEGORIES = {"coverage", "benefit"}
CON_CATEGORIES = {
    "exclusion", "waiting_period", "co_payment", "deductible",
    "room_rent_limit", "sub_limit", "claim_condition", "limitation",
}

# Step 6 validation -> Step 7 display status
_VALIDATION_MAP = {
    "verified_excerpt": "verified",
    "partially_supported": "partially_supported",
    "requires_human_review": "requires_review",
    "conflicting": "conflicting",
    "unsupported": "unsupported",
}

# --- Potential-impact wording (§4: explain meaning, never call harmful) -----
_CON_IMPACT = {
    "exclusion": "If this situation arises, the policy does not pay for the excluded treatment or condition (subject to any exception stated in the policy). Knowing this in advance helps you plan for possible out-of-pocket costs.",
    "waiting_period": "During this period, the policy generally does not pay for the affected treatment. If treatment is needed during the waiting period, costs may fall on you unless an exception applies.",
    "co_payment": "You may need to bear this share of each applicable eligible claim amount yourself, subject to the policy wording and other applicable conditions. The policy will pay only the remaining share.",
    "deductible": "You bear this amount yourself before the policy pays on an applicable claim (to the extent the clause states). It can affect what a claim actually reimburses you.",
    "room_rent_limit": "If the room charges exceed this limit, the amount payable may be reduced — in some policies proportionately across the whole hospital bill. Check the clause for how this is applied.",
    "sub_limit": "Payment for this specific treatment or condition is capped at the stated amount, even if the overall sum insured is higher.",
    "claim_condition": "Claims must meet this condition to be payable. Missing a step, document or deadline could delay or defeat a claim.",
    "limitation": "This limits what the policy will pay or cover in the circumstances described. The exact effect depends on the complete clause wording.",
}

_PRO_WHY = {
    "coverage": "Having this cover stated in the policy means eligible expenses of this kind can be claimed when the stated conditions are met.",
    "benefit": "This is an additional benefit stated in the policy, which can reduce your out-of-pocket costs when the stated conditions are met.",
}

# --- Transparent priority matrix (§6) ----------------------------------------
_HIGH_CON = {"exclusion", "waiting_period", "co_payment", "deductible"}


def prioritize(category: str, validation_status: str, extracted_value: str | None) -> tuple[str, list[str]]:
    """Priority from category + evidence quality + clarification need.

    Financial-impact potential is proxied by category (documented matrix),
    never by ML probability.
    """
    reasons: list[str] = []
    if validation_status == "conflicting":
        reasons.append("conflicting clauses — clarification prioritized over conclusions")
        return "high", reasons
    if category == "missing_information":
        reasons.append("information gap")
        return "high", reasons  # overridden per-type by caller for premium etc.
    if category in _HIGH_CON:
        reasons.append(f"{category} can directly affect whether/how much a claim pays")
        if extracted_value:
            reasons.append("a specific value is stated in the policy")
        if validation_status in ("verified", "partially_supported"):
            return "high", reasons
        return "medium", reasons
    if category in ("room_rent_limit", "sub_limit", "claim_condition", "limitation"):
        reasons.append(f"{category} affects payment in defined situations")
        return "medium", reasons
    reasons.append("informational benefit/restriction with explicit evidence")
    return "low", reasons


def _question_for_missing(f: InsuranceFinding) -> tuple[str, str, str]:
    """(question, reason, priority) for a missing-information finding."""
    by_rule = {
        "MISSING_SUM_INSURED_001": (
            "What is the sum insured under this policy, and where is it stated?",
            "The sum insured could not be located in the extracted text, but it determines the maximum cover available.",
            "high",
        ),
        "MISSING_PREMIUM_002": (
            "What premium is payable for this policy, and what does it cover for the policy period?",
            "The premium amount could not be located in the extracted text.",
            "medium",
        ),
        "MISSING_COPAYMENT_003": (
            "Does any co-payment apply to claims under this policy? If yes, what percentage and on which treatments?",
            "No co-payment condition could be located — confirm whether one applies before assuming claims are paid in full.",
            "medium",
        ),
        "MISSING_DEDUCTIBLE_004": (
            "Is there a deductible under this policy? If yes, what amount and how often does it apply?",
            "No deductible could be located — confirm whether one applies before assuming claims are paid in full.",
            "medium",
        ),
        "MISSING_WAITING_005": (
            "Is there a waiting period under this policy (initial, pre-existing disease, or disease-specific)?",
            "No waiting period could be located in the extracted text. Waiting periods are common in health policies, so verify directly.",
            "high",
        ),
        "MISSING_SCHEDULE_006": (
            "Can you provide the complete policy schedule showing sum insured, premium and key limits?",
            "Very little structured schedule information could be extracted from this document.",
            "high",
        ),
    }
    return by_rule.get(f.rule_id or "", (
        f"Please confirm: {f.title} — it could not be located in the extracted text.",
        "This information was not located during analysis.",
        "medium",
    ))


def _question_for_restriction(f: InsuranceFinding) -> tuple[str, str, str] | None:
    """Scope-clarification question for a restriction finding, or None when
    the clause already answers the scope question clearly."""
    detail = f.confidence_metadata.get("rule_detail", {}) if f.confidence_metadata else {}
    v = f.extracted_value
    if f.category == "co_payment":
        if detail.get("age_condition"):
            return (
                f"Does the {v} co-payment (with the stated age condition) apply to every hospitalization claim, or only to specific treatments or members?",
                "The policy states a co-payment with an age condition; its full applicability should be confirmed.",
                "high",
            )
        return (
            f"Does the {v} co-payment apply to every hospitalization claim, or only to specific treatments?",
            "The policy contains a co-payment condition, but its applicability must be confirmed against the complete policy terms.",
            "high",
        )
    if f.category == "deductible":
        if not detail.get("frequency_stated"):
            return (
                f"How often does the {v} deductible apply — per claim, per hospitalization, or per policy year?",
                "The deductible amount is stated, but how often it applies is not clear from the clause.",
                "high",
            )
        return None
    if f.category == "waiting_period":
        return (
            f"Exactly which treatments does the {v} waiting period apply to, and are accidents or other situations exempt from it?",
            "Waiting-period scope and exceptions determine whether early treatment is covered.",
            "high",
        )
    if f.category == "exclusion":
        return (
            "Are there any exceptions to this exclusion anywhere in the policy (for example for accidents or emergencies)?",
            "Exclusions sometimes have exceptions elsewhere in the policy that change how they apply.",
            "medium",
        )
    if f.category == "room_rent_limit":
        return (
            f"If room charges exceed {v}, are other hospital charges reduced proportionately, or only the room charges capped?",
            "How a room-rent limit is applied can materially change the payable amount.",
            "medium",
        )
    if f.category == "sub_limit":
        return (
            f"Under what conditions does the sub-limit of {v} apply, and does it share the overall sum insured?",
            "Sub-limit conditions (per hospitalization/per year, shared limits) affect real payouts.",
            "medium",
        )
    if f.category == "claim_condition":
        return (
            "What exactly must be submitted, and by when, for a claim to be payable under this condition?",
            "Claim conditions can defeat a claim if a step or deadline is missed.",
            "medium",
        )
    return None


def _question_for_conflict(f: InsuranceFinding) -> tuple[str, str, str]:
    return (
        f"Two parts of the policy appear to conflict regarding '{f.title}' — which wording applies, and can this be confirmed in writing?",
        "Conflicting clauses were detected; the engine does not assume which statement prevails.",
        "high",
    )


def _question_for_review(f: InsuranceFinding) -> tuple[str, str, str]:
    return (
        f"Please confirm the exact meaning of the clause behind '{f.title}' (page {f.page_number}) — analysis confidence was low.",
        "This finding is only partially supported by the extracted evidence and needs verification against the original document.",
        "medium",
    )


async def build_presentation(db: AsyncSession, *, document: Document, analysis: Analysis) -> dict:
    """(Re)build AnalysisFinding pros/cons/questions for one attempt."""
    findings = list(
        (
            await db.scalars(
                select(InsuranceFinding)
                .where(InsuranceFinding.analysis_id == analysis.id)
                .order_by(InsuranceFinding.category.asc(), InsuranceFinding.id.asc())
            )
        ).all()
    )

    await db.execute(
        delete(AnalysisFinding).where(AnalysisFinding.analysis_id == analysis.id)
    )

    counts = {"pros": 0, "cons": 0, "questions": 0, "excluded_unsupported": 0}
    seen_question_texts: set[str] = set()
    restriction_titles = [f.title for f in findings if f.category in CON_CATEGORIES]

    def _extra(f: InsuranceFinding, priority: str, reasons: list[str]) -> dict:
        return {
            "insurance_finding_id": f.id,
            "priority": priority,
            "priority_reasons": reasons,
            "validation_status": _VALIDATION_MAP.get(f.validation_status, "requires_review"),
            "evidence_status": f.evidence_status,
            "explanation_method": f.explanation_method,
            "related_restrictions": restriction_titles if f.category in PRO_CATEGORIES else [],
            "evidence": f.evidence,
            "model_version": f.model_version,
        }

    def _add(kind, f, priority, reasons, importance, explanation=None):
        db.add(
            AnalysisFinding(
                document_id=document.id,
                analysis_id=analysis.id,
                kind=kind,
                category=f.category,
                title=f.title,
                explanation=explanation or f.summary,
                importance=importance,
                supporting_excerpt=f.supporting_excerpt,
                page_number=f.page_number,
                clause_reference=f.clause_id,
                confidence=None,  # ML confidence is never shown as a score here
                evidence_status=f.evidence_status,
                extra=_extra(f, priority, reasons),
            )
        )
        counts[{"pro": "pros", "con": "cons", "question": "questions"}[kind]] += 1

    for f in findings:
        validation = _VALIDATION_MAP.get(f.validation_status, "requires_review")
        if validation == "unsupported":
            counts["excluded_unsupported"] += 1
            continue

        if f.category in PRO_CATEGORIES and f.evidence_status != "not_found":
            priority, reasons = prioritize(f.category, validation, f.extracted_value)
            why = _PRO_WHY.get(f.category, "Stated in the policy.")
            if restriction_titles:
                why += (
                    " Note: this policy also contains restrictions/conditions (see Cons) "
                    "that may apply alongside this benefit."
                )
            _add("pro", f, priority, reasons, why)
        elif f.category in CON_CATEGORIES:
            priority, reasons = prioritize(f.category, validation, f.extracted_value)
            _add("con", f, priority, reasons, _CON_IMPACT.get(f.category, ""))

        # Questions (§5): only from real findings.
        q = None
        q_kind = None
        if f.category == "missing_information":
            q = _question_for_missing(f)
            q_kind = "missing"
        elif validation == "conflicting":
            q = _question_for_conflict(f)
            q_kind = "conflict"
        elif f.category in CON_CATEGORIES:
            q = _question_for_restriction(f)
            q_kind = "restriction" if q else None
            if q is None and validation in ("partially_supported", "requires_review"):
                q = _question_for_review(f)
                q_kind = "review"
        elif validation in ("partially_supported", "requires_review"):
            q = _question_for_review(f)
            q_kind = "review"

        if q and q[0] not in seen_question_texts:
            seen_question_texts.add(q[0])
            question_text, reason, q_priority = q
            db.add(
                AnalysisFinding(
                    document_id=document.id,
                    analysis_id=analysis.id,
                    kind="question",
                    category=f.category,
                    title=question_text,
                    explanation=question_text,
                    importance=reason,
                    supporting_excerpt=f.supporting_excerpt,
                    page_number=f.page_number,
                    clause_reference=f.clause_id,
                    confidence=None,
                    evidence_status=f.evidence_status,
                    extra={
                        **_extra(f, q_priority, [reason]),
                        "related_finding_id": f.id,
                        "related_condition": f.title,
                        # Step 14: lets the presentation layer re-render
                        # this question in the user's language without
                        # touching the stored English evidence.
                        "question_kind": q_kind,
                        "question_value": f.extracted_value,
                    },
                )
            )
            counts["questions"] += 1

    await db.flush()
    logger.info(
        "presentation.built analysis=%s pros=%d cons=%d questions=%d excluded_unsupported=%d",
        analysis.id, counts["pros"], counts["cons"], counts["questions"], counts["excluded_unsupported"],
    )
    return counts
