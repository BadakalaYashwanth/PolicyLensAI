"""Policy retrieval tools (Step 11 §5): summary + findings.

Cores delegate to existing services (`document_service`,
`analysis_service`, Step 10 `reporting.data`). Ownership is enforced
by those services; foreign ids surface as `resource_not_found`.
"""

from typing import TYPE_CHECKING

from app.database.models.finding import AnalysisFinding
from app.services.job_service import empty_overview
from sqlalchemy import func, select

from mcp_server.dependencies import (
    call_tool,
    enveloped,
    db_session,
    load_latest_analysis,
    load_owned_document,
    load_report_snapshot,
    require_analysis,
    validate_id,
)
from mcp_server.errors import invalid_argument, success
from mcp_server.schemas import CategoryArg, IdArg

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer


def _finding_dict(f) -> dict:
    return {
        "title": f.title,
        "explanation": f.explanation,
        "importance": f.importance,
        "related_condition": f.related_condition,
        "priority": f.priority,
        "validation_status": f.validation_status,
        "category": f.category,
        "page_number": f.page_number,
        "clause_reference": f.clause_reference,
        "section_name": f.section_name,
        "excerpt": f.excerpt,
    }


@enveloped("get_policy_summary")
async def get_policy_summary(*, user_id: str, document_id: str) -> dict:
    """Tool 1 core: overview + analysis status (spec §5)."""
    document_id = validate_id(document_id, "document_id")
    async with db_session() as db:
        document = await load_owned_document(db, user_id=user_id, document_id=document_id)
        analysis = await load_latest_analysis(db, document=document, user_id=user_id)
        overview = {**empty_overview(), **((analysis.overview if analysis else None) or {})}
        counts = {"pros": 0, "cons": 0, "questions": 0}
        kind_map = {"pro": "pros", "con": "cons", "question": "questions"}
        if analysis is not None:
            rows = await db.execute(
                select(AnalysisFinding.kind, func.count())
                .where(AnalysisFinding.analysis_id == analysis.id)
                .group_by(AnalysisFinding.kind)
            )
            for kind, n in rows.all():
                if kind in kind_map:
                    counts[kind_map[kind]] = int(n)
        missing_fields = [k for k, v in overview.items() if v is None]
        data = {
            "document_id": document.id,
            "document_name": document.original_filename,
            "analysis_id": analysis.id if analysis else None,
            "analysis_status": {
                "analysis": analysis.analysis_status if analysis else "not_started",
                "extraction": analysis.extraction_status if analysis else "not_started",
                "ml": analysis.ml_status if analysis else "not_started",
                "hybrid": analysis.hybrid_status if analysis else "not_started",
            },
            "overview": overview,
            "missing_overview_fields": missing_fields,
            "finding_counts": counts,
            "supporting_references": (
                "Overview values come from the saved extraction of the uploaded "
                "document; null fields were not found in the document."
            ),
        }
        return success(
            "get_policy_summary", data,
            "Policy summary retrieved." if analysis else
            "Document found; no analysis has been run for it yet.",
        )


@enveloped("get_policy_findings")
async def get_policy_findings(
    *, user_id: str, document_id: str, category: str | None = None
) -> dict:
    """Tool 2 core: pros/cons/waiting/exclusions/conditions/questions."""
    document_id = validate_id(document_id, "document_id")
    async with db_session() as db:
        document = await load_owned_document(db, user_id=user_id, document_id=document_id)
        analysis = require_analysis(
            await load_latest_analysis(db, document=document, user_id=user_id)
        )
        snapshot = await load_report_snapshot(db, document=document, analysis=analysis)

    groups = {
        "pros": [_finding_dict(f) for f in snapshot.pros],
        "cons": [_finding_dict(f) for f in snapshot.cons],
        "waiting_periods": [_finding_dict(f) for f in snapshot.waiting_periods],
        "exclusions": [_finding_dict(f) for f in snapshot.exclusions],
        "conditions": [_finding_dict(f) for f in snapshot.conditions],
        "questions": [_finding_dict(f) for f in snapshot.questions],
    }
    if category:
        cleaned = category.strip().lower()
        if cleaned in groups:
            data = {cleaned: groups[cleaned]}
        else:
            pool = groups["pros"] + groups["cons"]
            filtered = [f for f in pool if (f.get("category") or "") == cleaned]
            if not filtered:
                raise invalid_argument(
                    "Unknown category. Use a group (pros, cons, waiting_periods, "
                    "exclusions, conditions, questions) or a finding category "
                    "present in this policy."
                )
            data = {"findings": filtered}
    else:
        data = groups
    data["document_id"] = document.id
    data["analysis_id"] = analysis.id
    data["open_conflicts"] = snapshot.conflicts_open
    return success("get_policy_findings", data, "Policy findings retrieved.")


def register(mcp: "MCPServer") -> None:
    @mcp.tool(
        name="get_policy_summary",
        description=(
            "Get a policy document's overview (insurer, policy name/type, sum "
            "insured, premium, period, waiting/co-payment summaries), its "
            "analysis status, finding counts, and which overview fields were "
            "not found in the uploaded document. Owner-only."
        ),
    )
    async def _get_policy_summary_tool(document_id: IdArg) -> dict:
        return await call_tool(
            "get_policy_summary", get_policy_summary, document_id=document_id
        )

    @mcp.tool(
        name="get_policy_findings",
        description=(
            "Get saved analysis findings for a policy document: pros, cons, "
            "waiting periods, exclusions, important conditions and questions — "
            "each with evidence status, page reference and verbatim excerpt. "
            "Optionally filter by group or finding category. Owner-only."
        ),
    )
    async def _get_policy_findings_tool(
        document_id: IdArg, category: CategoryArg = None
    ) -> dict:
        return await call_tool(
            "get_policy_findings", get_policy_findings,
            document_id=document_id, category=category,
        )
