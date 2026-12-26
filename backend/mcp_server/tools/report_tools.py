"""Report tools (Step 11 §6): metadata + generation via Step 10.

Generation reuses `report_service` exactly as the REST API does.
Duplicate in-flight generations are coalesced, and an existing ready
report for the same analysis+type is returned instead of regenerating
(unless `force_new_version` is explicitly set). Storage paths are
never exposed; downloads are referenced by the authenticated REST path.
"""

from typing import TYPE_CHECKING

from sqlalchemy import desc, select

from app.database.models.report import Report
from app.services import report_service
from app.services.analysis_service import get_latest_analysis, get_owned_analysis

from mcp_server.dependencies import (
    call_tool,
    enveloped,
    db_session,
    load_owned_document,
    require_analysis,
    validate_id,
)
from mcp_server.errors import success
from mcp_server.schemas import IdArg, OptionalIdArg, ReportTypeArg

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

DOWNLOAD_PATH = "/api/v1/reports/{report_id}/download"


def _report_data(report: Report, *, is_stale: bool = False, reused_existing: bool | None = None) -> dict:
    data = {
        "report_id": report.id,
        "document_id": report.document_id,
        "analysis_id": report.analysis_id,
        "report_type": report.report_type or "full",
        "version": report.version or 1,
        "status": report.status,
        "language": report.language,
        "error_message": report.error_message,
        "file_size_bytes": report.file_size_bytes,
        "is_stale": is_stale,
        # Relative authenticated REST path — never a storage path or public URL.
        "download_reference": (
            DOWNLOAD_PATH.format(report_id=report.id)
            if report.status == "ready" and report.storage_key
            else None
        ),
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "updated_at": report.updated_at.isoformat() if report.updated_at else None,
    }
    if reused_existing is not None:
        data["reused_existing"] = reused_existing
    return data


async def _is_stale(db, report: Report) -> bool:
    if not report.analysis_id:
        return False
    latest = await get_latest_analysis(
        db, document_id=report.document_id, owner_id=report.owner_id
    )
    return bool(latest and latest.id != report.analysis_id)


@enveloped("get_policy_report")
async def get_policy_report(*, user_id: str, report_id: str) -> dict:
    """Tool 5 core: report metadata + authorized download reference."""
    report_id = validate_id(report_id, "report_id")
    async with db_session() as db:
        report = await report_service.get_owned_report(
            db, report_id=report_id, owner_id=user_id
        )
        return success(
            "get_policy_report",
            _report_data(report, is_stale=await _is_stale(db, report)),
            "Report metadata retrieved.",
        )


@enveloped("generate_policy_report")
async def generate_policy_report(
    *,
    user_id: str,
    document_id: str,
    analysis_id: str | None = None,
    report_type: str = "full",
    force_new_version: bool = False,
) -> dict:
    """Tool 6 core: start (or reuse) Step 10 report generation."""
    document_id = validate_id(document_id, "document_id")
    if report_type not in ("full", "executive"):
        from mcp_server.errors import invalid_argument

        raise invalid_argument("report_type must be 'full' or 'executive'.")
    async with db_session() as db:
        document = await load_owned_document(db, user_id=user_id, document_id=document_id)
        if analysis_id:
            analysis_id = validate_id(analysis_id, "analysis_id")
            analysis = await get_owned_analysis(db, analysis_id=analysis_id, owner_id=user_id)
            if analysis.document_id != document.id:
                from mcp_server.errors import invalid_argument

                raise invalid_argument("analysis_id does not belong to this document.")
        else:
            analysis = require_analysis(
                await get_latest_analysis(db, document_id=document.id, owner_id=user_id)
            )

        if not force_new_version:
            existing = await db.scalar(
                select(Report)
                .where(
                    Report.analysis_id == analysis.id,
                    Report.report_type == report_type,
                    Report.owner_id == user_id,
                )
                .order_by(desc(Report.created_at))
                .limit(1)
            )
            if existing is not None and existing.status in ("pending", "generating", "ready"):
                return success(
                    "generate_policy_report",
                    _report_data(existing, reused_existing=True),
                    "An active or ready report already exists for this analysis; "
                    "returning it instead of regenerating.",
                )

        report = await report_service.create_report(
            db,
            owner_id=user_id,
            document_id=document.id,
            analysis_id=analysis.id,
            report_type=report_type,
            language="en",
        )
    report_service.schedule_generation(report.id)
    return success(
        "generate_policy_report",
        _report_data(report, reused_existing=False),
        "Report generation started; poll get_policy_report for its status.",
    )


def register(mcp: "MCPServer") -> None:
    @mcp.tool(
        name="get_policy_report",
        description=(
            "Get metadata for a generated PDF report: document/analysis ids, "
            "type, version, status, size, staleness, and (only when ready) "
            "the authenticated download reference. Owner-only."
        ),
    )
    async def _get_policy_report_tool(report_id: IdArg) -> dict:
        return await call_tool(
            "get_policy_report", get_policy_report, report_id=report_id
        )

    @mcp.tool(
        name="generate_policy_report",
        description=(
            "Generate a PDF policy report (full or executive) from the saved "
            "analysis using the existing Step 10 renderer. Returns immediately "
            "with the report id and pending status; poll get_policy_report. "
            "Reuses an in-flight or ready report for the same analysis unless "
            "force_new_version is true. Owner-only."
        ),
    )
    async def _generate_policy_report_tool(
        document_id: IdArg,
        analysis_id: OptionalIdArg = None,
        report_type: ReportTypeArg = "full",
        force_new_version: bool = False,
    ) -> dict:
        return await call_tool(
            "generate_policy_report", generate_policy_report,
            document_id=document_id, analysis_id=analysis_id,
            report_type=report_type, force_new_version=force_new_version,
        )
