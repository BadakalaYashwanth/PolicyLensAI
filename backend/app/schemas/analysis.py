"""Analysis schemas — result structure prepared for Steps 4–9 (Step 3 §9)."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel

# --- Request/response for initiating analysis -------------------------------


class AnalyseResponse(BaseModel):
    document_id: str
    analysis_id: str
    job_id: str
    status: str
    message: str = "Analysis job queued"


# --- Stored-result shapes ----------------------------------------------------


class PolicyOverviewOut(BaseModel):
    insurer: str | None = None
    policy_name: str | None = None
    policy_type: str | None = None
    premium: str | None = None
    sum_insured: str | None = None
    policy_period: str | None = None
    waiting_periods: str | None = None
    copayment: str | None = None
    important_conditions: str | None = None


class FindingOut(BaseModel):
    id: str
    kind: str
    category: str | None = None
    title: str
    explanation: str
    # Step 14: localized presentation twins. `title`/`explanation`/
    # `supporting_excerpt` stay in the original (English) wording;
    # these carry the user's selected language when it differs.
    translated_title: str | None = None
    translated_explanation: str | None = None
    translation_status: str | None = None
    source_language: str = "en"
    importance: str | None = None
    supporting_excerpt: str | None = None
    page_number: int | None = None
    clause_reference: str | None = None
    confidence: float | None = None
    evidence_status: str | None = None
    extra: dict | None = None


class AnalysisResultOut(BaseModel):
    """Complete stored result for one analysis (empty until Steps 4–9 run)."""

    analysis_id: str
    document_id: str
    status: str
    overview: PolicyOverviewOut
    pros: list[FindingOut]
    cons: list[FindingOut]
    questions: list[FindingOut]
    # True while the Step 4+ pipeline has not populated real content. The
    # frontend uses this to show an honest "not yet available" state.
    pipeline_pending: bool = True
    # Step 14: language the presentation was localized into + its status.
    language: str = "en"
    translation_status: str = "source"


class AnalysisPublic(ORMModel):
    id: str
    document_id: str
    analysis_status: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class AnalysisHistoryItem(BaseModel):
    id: str
    document_id: str
    document_name: str
    analysis_date: datetime
    status: str
    report_available: bool
