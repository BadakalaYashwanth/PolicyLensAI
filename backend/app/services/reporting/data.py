"""Report data preparation (Step 10 §4).

Reads ONLY saved analysis rows (overview JSON, Step 7 presentation
findings, Step 4 clauses/sections/fields, Step 6 conflicts). Missing
values stay None here and render as "Not found in uploaded document".
No fresh analysis, no LLM, no new findings are created at render time,
so the report is reproducible from the saved analysis version.
"""

import json
import re
from dataclasses import dataclass, field as dc_field
from datetime import datetime

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)


def _human_clause_reference(value: str | None) -> str | None:
    """Presentation rows sometimes store the source clause UUID as the
    reference; only human-readable references belong in the PDF."""
    if not value:
        return None
    value = value.strip()
    if _UUID_RE.match(value):
        return None
    return value

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.analysis_conflict import AnalysisConflict
from app.database.models.document import Document
from app.database.models.extracted_clause import ExtractedClause
from app.database.models.extracted_field import ExtractedField
from app.database.models.extracted_section import ExtractedSection
from app.database.models.finding import AnalysisFinding
from app.database.models.report import Report
from app.services.job_service import empty_overview

NOT_FOUND_LABEL = "Not found in uploaded document"
CONDITION_CATEGORIES = (
    "co_payment",
    "deductible",
    "room_rent_limit",
    "sub_limit",
    "claim_condition",
    "icu_restriction",
)
MAX_EVIDENCE_ITEMS = 50

VALIDATION_LABELS = {
    "verified": "Verified in policy",
    "partially_supported": "Partially supported",
    "requires_review": "Requires review",
    "conflicting": "Conflicting clauses",
    "unsupported": "Unsupported",
}
PRIORITY_LABELS = {"high": "High", "medium": "Medium", "low": "Low"}


@dataclass
class FindingView:
    title: str
    explanation: str
    importance: str | None
    related_condition: str | None
    excerpt: str | None
    page_number: int | None
    clause_reference: str | None
    section_name: str | None
    category: str | None
    priority: str | None
    validation_status: str | None
    # Step 14: original (English) wording kept beside the localized
    # presentation; question rows also carry their template kind.
    original_title: str = ""
    original_explanation: str = ""
    translation_status: str = "source"
    question_kind: str | None = None
    question_value: str | None = None
    related_condition_original: str | None = None


@dataclass
class EvidenceView:
    excerpt: str
    page_number: int | None
    clause_reference: str | None
    section_name: str | None
    validation_status: str | None


@dataclass
class ReportData:
    report_id: str
    report_type: str
    version: int
    document_id: str
    document_name: str
    analysis_id: str
    generated_at: datetime
    overview: dict = dc_field(default_factory=dict)
    pros: list[FindingView] = dc_field(default_factory=list)
    cons: list[FindingView] = dc_field(default_factory=list)
    questions: list[FindingView] = dc_field(default_factory=list)
    waiting_periods: list[FindingView] = dc_field(default_factory=list)
    exclusions: list[FindingView] = dc_field(default_factory=list)
    conditions: list[FindingView] = dc_field(default_factory=list)
    evidence: list[EvidenceView] = dc_field(default_factory=list)
    evidence_truncated: bool = False
    conflicts_open: int = 0
    # Step 14 language metadata (set by localize_report_data).
    language: str = "en"
    original_language: str = "en"
    translation_status: str = "source"


def _extra_of(finding: AnalysisFinding) -> dict:
    extra = finding.extra or {}
    if isinstance(extra, str):
        try:
            extra = json.loads(extra)
        except ValueError:
            return {}
    return extra if isinstance(extra, dict) else {}


def _view(finding: AnalysisFinding, section_name: str | None) -> FindingView:
    extra = _extra_of(finding)
    return FindingView(
        title=finding.title or "",
        explanation=finding.explanation or "",
        importance=finding.importance,
        related_condition=extra.get("related_condition"),
        excerpt=finding.supporting_excerpt,
        page_number=finding.page_number,
        clause_reference=_human_clause_reference(finding.clause_reference),
        section_name=section_name,
        category=finding.category,
        priority=extra.get("priority"),
        validation_status=extra.get("validation_status"),
        question_kind=extra.get("question_kind"),
        question_value=extra.get("question_value"),
        related_condition_original=extra.get("related_condition"),
    )


async def prepare_report_data(
    db: AsyncSession,
    *,
    report: Report,
    document: Document,
    analysis: Analysis,
    generated_at: datetime,
) -> ReportData:
    overview = {**(empty_overview()), **(analysis.overview or {})}
    # Policy number is not an overview key; use the extracted field when present.
    policy_number = await db.scalar(
        select(ExtractedField.value).where(
            ExtractedField.analysis_id == analysis.id,
            ExtractedField.field_name == "policy_number",
            ExtractedField.value.is_not(None),
        )
    )
    if policy_number:
        overview["policy_number"] = policy_number

    # Section-name lookup keyed by (page, verbatim clause text) — the
    # presentation builder stores clause originals as excerpts.
    sections = {
        s.id: s.title
        for s in await db.scalars(
            select(ExtractedSection).where(ExtractedSection.analysis_id == analysis.id)
        )
    }
    section_by_clause_text: dict[tuple[int | None, str], str | None] = {}
    for clause in await db.scalars(
        select(ExtractedClause).where(ExtractedClause.analysis_id == analysis.id)
    ):
        section_by_clause_text[(clause.page_number, clause.original_text or "")] = sections.get(
            getattr(clause, "section_id", "") or ""
        )

    def section_for(finding: AnalysisFinding) -> str | None:
        return section_by_clause_text.get((finding.page_number, finding.supporting_excerpt or ""))

    findings = list(
        (
            await db.scalars(
                select(AnalysisFinding)
                .where(AnalysisFinding.analysis_id == analysis.id)
                .order_by(AnalysisFinding.created_at.asc(), AnalysisFinding.id.asc())
            )
        ).all()
    )
    pros = [_view(f, section_for(f)) for f in findings if f.kind == "pro"]
    cons = [_view(f, section_for(f)) for f in findings if f.kind == "con"]
    questions = [_view(f, section_for(f)) for f in findings if f.kind == "question"]

    conflicts_open = await db.scalar(
        select(func.count()).select_from(AnalysisConflict).where(
            AnalysisConflict.analysis_id == analysis.id,
            AnalysisConflict.resolution_status == "open",
        )
    )

    evidence: list[EvidenceView] = []
    seen: set[tuple[int | None, str]] = set()
    for f in findings:
        if not f.supporting_excerpt:
            continue
        key = (f.page_number, f.supporting_excerpt)
        if key in seen:
            continue
        seen.add(key)
        evidence.append(EvidenceView(
            excerpt=f.supporting_excerpt,
            page_number=f.page_number,
            clause_reference=_human_clause_reference(f.clause_reference),
            section_name=section_for(f),
            validation_status=_extra_of(f).get("validation_status"),
        ))
    truncated = len(evidence) > MAX_EVIDENCE_ITEMS
    evidence = evidence[:MAX_EVIDENCE_ITEMS]

    data = ReportData(
        report_id=report.id,
        report_type=report.report_type or "full",
        version=report.version or 1,
        document_id=document.id,
        document_name=document.original_filename or "policy document",
        analysis_id=analysis.id,
        generated_at=generated_at,
        overview=overview,
        pros=pros,
        cons=cons,
        questions=questions,
        waiting_periods=[c for c in cons if c.category == "waiting_period"],
        exclusions=[c for c in cons if c.category == "exclusion"],
        conditions=[c for c in cons if c.category in CONDITION_CATEGORIES],
        evidence=evidence,
        evidence_truncated=truncated,
        conflicts_open=int(conflicts_open or 0),
    )
    localize_report_data(data, report.language or "en")
    return data


def localize_report_data(data: ReportData, language: str) -> None:
    """Step 14: localize finding presentation in place (dual evidence).

    Original title/explanation move to ``original_*`` fields; excerpts
    (evidence quotes) are never translated here — they stay verbatim in
    the evidence sections of every language. The report-level status
    is the worst case across findings.
    """
    from app.services.translation_service import (
        detect_language,
        localize_free_text_sync,
        localize_question,
        localize_title,
        validate_language,
    )

    code = validate_language(language)
    data.language = code
    # Original policy language from a sample of stored evidence text.
    sample = " ".join(
        (f.excerpt or "") for f in data.evidence[:8] if f.excerpt
    ) or " ".join(str(v) for v in data.overview.values() if v)
    data.original_language = detect_language(sample).language if sample.strip() else "en"
    if code == "en":
        data.translation_status = "source"
        return
    seen: set[int] = set()
    worst = "source"
    for view in (*data.pros, *data.cons, *data.questions):
        if id(view) in seen:
            continue
        seen.add(id(view))
        view.original_title = view.title
        view.original_explanation = view.explanation
        new_title = localize_title(code, view.title)
        if view.question_kind:
            new_expl = localize_question(
                view.question_kind,
                code,
                localize_title(code, view.related_condition_original or view.original_title),
                view.question_value,
            )
        else:
            new_expl = localize_free_text_sync(view.explanation, code)
        changed = new_expl != view.explanation
        view.title = new_title
        view.explanation = new_expl
        view.translation_status = "deterministic_template" if changed else "fallback_english"
        if view.translation_status == "fallback_english":
            worst = "fallback_english"
        elif worst == "source":
            worst = "deterministic_template"
    data.translation_status = worst


def executive_summary(data: ReportData) -> dict:
    """Deterministic executive summary derived from saved findings."""
    def priority_rank(f: FindingView) -> int:
        return {"high": 0, "medium": 1, "low": 2}.get(f.priority or "", 3)

    top_pros = sorted(data.pros, key=priority_rank)[:3]
    top_cons = sorted(data.cons, key=priority_rank)[:3]
    return {
        "pros_titles": [f.title for f in top_pros],
        "cons_titles": [f.title for f in top_cons],
        "waiting_titles": [f.title for f in data.waiting_periods],
        "exclusions_count": len(data.exclusions),
        "conditions_count": len(data.conditions),
        "attention_titles": [f.title for f in data.cons if f.priority == "high"][:5],
    }
