"""Evidence + questions tools (Step 11 §5, Tools 3–4)."""

from typing import TYPE_CHECKING

from sqlalchemy import select

from app.database.models.extracted_clause import ExtractedClause
from app.database.models.extracted_section import ExtractedSection
from app.database.models.finding import AnalysisFinding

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
from mcp_server.schemas import IdArg, OptionalIdArg
from mcp_server.tools.policy_tools import _finding_dict

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer


def _extra_of(finding) -> dict:
    """Mirror reporting.data: extra may be a dict or a JSON string."""
    import json

    extra = finding.extra or {}
    if isinstance(extra, str):
        try:
            extra = json.loads(extra)
        except ValueError:
            return {}
    return extra if isinstance(extra, dict) else {}


async def _section_title(db, clause: ExtractedClause) -> str | None:
    if not clause.section_id:
        return None
    return await db.scalar(
        select(ExtractedSection.title).where(ExtractedSection.id == clause.section_id)
    )


async def _related_findings(db, analysis_id: str, excerpt: str) -> list[AnalysisFinding]:
    return list(
        (
            await db.scalars(
                select(AnalysisFinding).where(
                    AnalysisFinding.analysis_id == analysis_id,
                    AnalysisFinding.supporting_excerpt == excerpt,
                )
            )
        ).all()
    )


@enveloped("get_policy_evidence")
async def get_policy_evidence(
    *,
    user_id: str,
    document_id: str,
    clause_id: str | None = None,
    finding_id: str | None = None,
) -> dict:
    """Tool 3 core: original clause text / evidence for a clause or finding."""
    if bool(clause_id) == bool(finding_id):
        raise invalid_argument(
            "Provide exactly one of clause_id or finding_id."
        )
    document_id = validate_id(document_id, "document_id")
    async with db_session() as db:
        document = await load_owned_document(db, user_id=user_id, document_id=document_id)
        analysis = require_analysis(
            await load_latest_analysis(db, document=document, user_id=user_id)
        )

        if finding_id:
            finding_id = validate_id(finding_id, "finding_id")
            finding = await db.scalar(
                select(AnalysisFinding).where(
                    AnalysisFinding.id == finding_id,
                    AnalysisFinding.analysis_id == analysis.id,
                )
            )
            if finding is None:
                raise invalid_argument("finding_id not found for this document's latest analysis.")
            clause = await db.scalar(
                select(ExtractedClause).where(
                    ExtractedClause.analysis_id == analysis.id,
                    ExtractedClause.original_text == (finding.supporting_excerpt or ""),
                    ExtractedClause.page_number == (finding.page_number or -1),
                )
            )
            extra = _extra_of(finding)
            data = {
                "document_id": document.id,
                "analysis_id": analysis.id,
                "source": "finding",
                "finding_id": finding.id,
                "clause_id": clause.id if clause else None,
                "original_text": finding.supporting_excerpt,
                "page_number": finding.page_number,
                "clause_reference": finding.clause_reference,
                "section_name": await _section_title(db, clause) if clause else None,
                "evidence_status": extra.get("validation_status", "requires_review"),
                "finding": {
                    "title": finding.title,
                    "kind": finding.kind,
                    "category": finding.category,
                },
                "related_findings": [
                    {"id": f.id, "title": f.title, "kind": f.kind}
                    for f in await _related_findings(db, analysis.id, finding.supporting_excerpt or "")
                ],
            }
        else:
            clause_id = validate_id(clause_id or "", "clause_id")
            clause = await db.scalar(
                select(ExtractedClause).where(
                    ExtractedClause.id == clause_id,
                    ExtractedClause.analysis_id == analysis.id,
                )
            )
            if clause is None:
                raise invalid_argument("clause_id not found for this document's latest analysis.")
            related = await _related_findings(db, analysis.id, clause.original_text or "")
            extra_statuses = [
                _extra_of(f).get("validation_status") for f in related
            ]
            data = {
                "document_id": document.id,
                "analysis_id": analysis.id,
                "source": "clause",
                "clause_id": clause.id,
                "original_text": clause.original_text,
                "page_number": clause.page_number,
                "clause_reference": clause.clause_number,
                "section_name": await _section_title(db, clause),
                "evidence_status": (
                    extra_statuses[0] if extra_statuses else "extracted (no saved finding)"
                ),
                "related_findings": [
                    {"id": f.id, "title": f.title, "kind": f.kind} for f in related
                ],
            }
        return success("get_policy_evidence", data, "Policy evidence retrieved.")


@enveloped("get_questions_to_ask")
async def get_questions_to_ask(*, user_id: str, document_id: str) -> dict:
    """Tool 4 core: policy-specific questions with reasons + priority."""
    document_id = validate_id(document_id, "document_id")
    async with db_session() as db:
        document = await load_owned_document(db, user_id=user_id, document_id=document_id)
        analysis = require_analysis(
            await load_latest_analysis(db, document=document, user_id=user_id)
        )
        snapshot = await load_report_snapshot(db, document=document, analysis=analysis)

    questions = []
    for f in snapshot.questions:
        item = _finding_dict(f)
        item["reason"] = f.explanation
        questions.append(item)
    return success(
        "get_questions_to_ask",
        {
            "document_id": document.id,
            "analysis_id": analysis.id,
            "questions": questions,
            "count": len(questions),
        },
        "Questions to ask retrieved.",
    )


def register(mcp: "MCPServer") -> None:
    @mcp.tool(
        name="get_policy_evidence",
        description=(
            "Get the original policy wording behind saved evidence. Provide "
            "exactly one of clause_id (extracted clause) or finding_id "
            "(presentation finding). Returns verbatim text, page number, "
            "section, evidence status and related findings. Owner-only."
        ),
    )
    async def _get_policy_evidence_tool(
        document_id: IdArg,
        clause_id: OptionalIdArg = None,
        finding_id: OptionalIdArg = None,
    ) -> dict:
        return await call_tool(
            "get_policy_evidence", get_policy_evidence,
            document_id=document_id, clause_id=clause_id, finding_id=finding_id,
        )

    @mcp.tool(
        name="get_questions_to_ask",
        description=(
            "Get the policy-specific questions to ask the insurer/advisor "
            "derived from this document's saved analysis, each with its "
            "reason, priority level and supporting evidence. Owner-only."
        ),
    )
    async def _get_questions_to_ask_tool(document_id: IdArg) -> dict:
        return await call_tool(
            "get_questions_to_ask", get_questions_to_ask, document_id=document_id
        )
