"""Evidence validation layer (Step 6 §7).

Runs BEFORE explanation generation. Every finding is checked against the
stored evidence; failures downgrade the validation status and are
preserved as reasons. Similarity scores are never treated as proof.
"""

from dataclasses import dataclass, field as dc_field

from app.services.insurance_analysis.context import AnalysisContext, ClauseContext
from app.services.insurance_analysis.rule_registry import RuleResult


@dataclass
class ValidationOutcome:
    status: str  # verified_excerpt | partially_supported | unsupported | conflicting | requires_human_review
    reasons: list[str] = dc_field(default_factory=list)
    requires_review: bool = False
    exception_hits: list[dict] = dc_field(default_factory=list)


def validate_result(
    ctx: AnalysisContext,
    result: RuleResult,
    retriever,
    conflict_clause_ids: set[str] | None = None,
) -> ValidationOutcome:
    """Validate one rule result against stored evidence."""
    reasons: list[str] = []
    conflict_clause_ids = conflict_clause_ids or set()

    # Missing-information findings: nothing to verify against text; they are
    # honest "not located" statements, always flagged for human review.
    if result.evidence_status == "not_found" or not result.evidence:
        return ValidationOutcome(
            status="requires_human_review",
            reasons=["no supporting clause located in extracted text"],
            requires_review=True,
        )

    verified = True
    review = result.requires_review
    for ev in result.evidence:
        cc = ctx.clause_by_id(ev.clause_id)
        if cc is None:
            reasons.append(f"clause {ev.clause_id} not found in stored extraction")
            verified = False
            continue
        if not (1 <= ev.page_number <= max(ctx.max_page, 1)):
            reasons.append(f"page {ev.page_number} outside document range 1..{ctx.max_page}")
            verified = False
        if ev.excerpt not in (cc.clause.original_text or ""):
            reasons.append("excerpt does not match stored original clause text")
            verified = False
        if cc.review_required:
            review = True
            reasons.append("ML prediction for supporting clause is low-confidence (review_required)")

    if not verified:
        return ValidationOutcome(status="unsupported", reasons=reasons, requires_review=True)

    # Conflicting evidence involved?
    if any(ev.clause_id in conflict_clause_ids for ev in result.evidence):
        return ValidationOutcome(
            status="conflicting",
            reasons=reasons + ["supporting clause participates in a detected conflict"],
            requires_review=True,
        )

    # Exceptions: look for related exclusion/limitation clauses (RAG) that
    # qualify this finding; surface them rather than hiding them.
    exception_hits: list[dict] = []
    primary = result.evidence[0]
    for hit in retriever.related(primary.clause_id, top_k=3):
        hit_labels = set(hit.get("labels", []))
        if hit_labels & {"exclusion", "limitation"} and hit["clause_id"] != primary.clause_id:
            exception_hits.append(hit)
    for hit in retriever.resolve_cross_references(ctx.clause_by_id(primary.clause_id)):
        exception_hits.append({**hit, "via": "cross_reference"})
    if exception_hits:
        reasons.append("related exception/limitation clauses retrieved — read together with this finding")

    if review:
        return ValidationOutcome(
            status="partially_supported",
            reasons=reasons,
            requires_review=True,
            exception_hits=exception_hits,
        )
    return ValidationOutcome(
        status="verified_excerpt",
        reasons=reasons,
        requires_review=False,
        exception_hits=exception_hits,
    )
