"""Shared helpers for rule modules."""

import re

from app.services.insurance_analysis.context import AnalysisContext, ClauseContext
from app.services.insurance_analysis.rule_registry import EvidenceRef


def ref(cc: ClauseContext) -> EvidenceRef:
    return EvidenceRef(
        clause_id=cc.clause.id,
        page_number=cc.clause.page_number,
        excerpt=cc.clause.original_text,
    )


_MONEY_TEXT_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*\d+(?:,\d+)*(?:\.\d{1,2})?", re.I)
_PERCENT_TEXT_RE = re.compile(r"\d+(?:\.\d+)?\s*%")


def money_value_in_text(text: str) -> str | None:
    """First verbatim money amount in clause text (rule fallback when the
    ML entity is missing, e.g. a co_payment-labelled clause with no
    PERCENTAGE entity). Returns None when no amount is stated."""
    m = _MONEY_TEXT_RE.search(text or "")
    return m.group(0) if m else None


def percent_value_in_text(text: str) -> str | None:
    m = _PERCENT_TEXT_RE.search(text or "")
    return "".join(m.group(0).split()) if m else None


def first_entity_value(cc: ClauseContext, *types: str) -> str | None:
    for t in types:
        ents = cc.entities_of_type(t)
        if ents:
            return ents[0].get("value")
    return None


def is_pre_existing(cc: ClauseContext) -> bool:
    text = cc.text.lower()
    return "pre-existing" in text or "pre existing" in text


def status_for(cc: ClauseContext) -> str:
    """ML low-confidence routes the rule result to human review."""
    return "requires_review" if cc.review_required else "matched"


def excerpt_of(cc: ClauseContext, limit: int = 600) -> str:
    text = cc.clause.original_text or ""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"
