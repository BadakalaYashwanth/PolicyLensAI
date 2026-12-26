"""Step 6 hybrid-engine API schemas.

Findings distinguish verified evidence, ML predictions, rule-derived
results and explanations via evidence_status / validation_status /
explanation_method. Nothing here is a final Pro/Con (Step 7).
"""

from pydantic import BaseModel, Field


class EvidenceRefOut(BaseModel):
    clause_id: str | None = None
    page_number: int | None = None
    excerpt: str | None = None
    value: str | None = None
    relation: str | None = None
    retrieval_score: float | None = None


class FindingOut(BaseModel):
    id: str
    category: str
    title: str
    summary: str
    detailed_explanation: str
    explanation_method: str
    extracted_value: str | None = None
    original_clause_text: str | None = None
    supporting_excerpt: str | None = None
    evidence: list[EvidenceRefOut] = Field(default_factory=list)
    page_number: int | None = None
    clause_id: str | None = None
    rule_id: str | None = None
    ml_prediction: dict = Field(default_factory=dict)
    model_version: str | None = None
    evidence_status: str
    validation_status: str
    confidence_metadata: dict = Field(default_factory=dict)
    requires_review: bool = False
    created_at: str | None = None


class FindingsResponse(BaseModel):
    analysis_id: str
    document_id: str
    hybrid_status: str
    items: list[FindingOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class EvidenceListResponse(BaseModel):
    analysis_id: str
    items: list[EvidenceRefOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class ConflictOut(BaseModel):
    id: str
    conflict_type: str
    severity: str
    description: str
    related_evidence: list[EvidenceRefOut] = Field(default_factory=list)
    resolution_status: str
    requires_review: bool = True
    created_at: str | None = None


class ConflictsResponse(BaseModel):
    analysis_id: str
    items: list[ConflictOut] = Field(default_factory=list)
    total: int = 0


class PolicyOverviewOut(BaseModel):
    insurer: str | None = None
    policy_name: str | None = None
    policy_type: str | None = None
    sum_insured: str | None = None
    premium: str | None = None
    policy_period: str | None = None


class SummaryFindingOut(BaseModel):
    category: str
    title: str
    extracted_value: str | None = None
    page_number: int | None = None
    validation_status: str


class PolicySummaryOut(BaseModel):
    analysis_id: str
    document_id: str
    hybrid_status: str
    overview: PolicyOverviewOut
    coverage: list[SummaryFindingOut] = Field(default_factory=list)
    restrictions: list[SummaryFindingOut] = Field(default_factory=list)
    information_gaps: list[SummaryFindingOut] = Field(default_factory=list)
    conflicts_count: int = 0
    findings_count: int = 0
    review_required_count: int = 0
    disclaimer: str = (
        "Rule-derived findings from extracted policy evidence with ML predictions. "
        "Items flagged for review or marked not-verified were not fully confirmed "
        "against the document text. This is not a final Pros/Cons assessment."
    )


class HybridStatusOut(BaseModel):
    analysis_id: str
    document_id: str
    hybrid_status: str
    ml_status: str
    extraction_status: str
    findings_count: int = 0
    rule_executions_count: int = 0
    conflicts_count: int = 0
    review_required_count: int = 0
    unsupported_count: int = 0


class RunAnalysisResponse(BaseModel):
    document_id: str
    analysis_id: str
    hybrid_status: str
    message: str
