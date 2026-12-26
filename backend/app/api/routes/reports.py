"""Report generation endpoints (Step 10).

Spec-shaped surface alongside the Step 3 foundation routes:
  POST   /reports/generate          -> create + background-render (202 pending)
  GET    /reports                   -> list (optional ?document_id=)
  GET    /reports/{report_id}       -> one
  GET    /reports/{report_id}/download -> authenticated owner-only PDF stream
  DELETE /reports/{report_id}       -> delete row + private file

Reports never overwrite: every generation creates a new versioned row.
Legacy routes under /documents/{id}/report delegate here.
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import conflict, not_found
from app.database.base import GUID
from app.database.session import get_db
from app.api.deps import get_current_user
from app.database.models.user import User
from app.schemas.report import ReportGenerateRequest, ReportPublic
from app.services import report_service, storage_service
from app.services.analysis_service import get_latest_analysis

router = APIRouter(prefix="/reports", tags=["reports"])


def _public(report, *, is_stale: bool = False) -> ReportPublic:
    return ReportPublic(
        id=report.id,
        document_id=report.document_id,
        analysis_id=report.analysis_id,
        owner_id=report.owner_id,
        status=report.status,
        report_type=report.report_type or "full",
        version=report.version or 1,
        language=report.language,
        translation_status=getattr(report, "translation_status", None) or "source",
        original_language=getattr(report, "original_language", None) or "en",
        error_message=report.error_message,
        file_size_bytes=report.file_size_bytes,
        download_available=report.status == "ready" and bool(report.storage_key),
        is_stale=is_stale,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


async def _stale_flag(db: AsyncSession, report) -> bool:
    if not report.analysis_id:
        return False
    latest = await get_latest_analysis(
        db, document_id=report.document_id, owner_id=report.owner_id
    )
    return bool(latest and latest.id != report.analysis_id)


@router.post("/generate", response_model=ReportPublic, status_code=202)
async def generate_report(
    payload: ReportGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = await report_service.create_report(
        db,
        owner_id=current_user.id,
        document_id=payload.document_id,
        analysis_id=payload.analysis_id,
        report_type=payload.report_type,
        language=payload.language,
    )
    report_service.schedule_generation(report.id)
    return _public(report)


@router.get("", response_model=list[ReportPublic])
async def list_reports(
    document_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reports = await report_service.list_reports(
        db, owner_id=current_user.id, document_id=document_id
    )
    out = []
    # Latest analysis per document (stale detection without N+1 blowups
    # for typical report counts).
    latest_by_doc: dict[str, str | None] = {}
    for r in reports:
        if r.document_id not in latest_by_doc:
            latest = await get_latest_analysis(
                db, document_id=r.document_id, owner_id=current_user.id
            )
            latest_by_doc[r.document_id] = latest.id if latest else None
        is_stale = bool(
            latest_by_doc[r.document_id] and r.analysis_id != latest_by_doc[r.document_id]
        )
        out.append(_public(r, is_stale=is_stale))
    return out


@router.get("/{report_id}", response_model=ReportPublic)
async def get_report(
    report_id: str = GUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = await report_service.get_owned_report(
        db, report_id=report_id, owner_id=current_user.id
    )
    return _public(report, is_stale=await _stale_flag(db, report))


@router.get("/{report_id}/download")
async def download_report(
    report_id: str = GUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Authenticated, owner-only streaming download. No public URL."""
    report = await report_service.get_owned_report(
        db, report_id=report_id, owner_id=current_user.id
    )
    if report.status != "ready" or not report.storage_key:
        raise conflict("report_not_ready", "Report is not ready for download yet.")
    path = storage_service.resolve_stored_path(report.storage_key)
    if path is None or not path.exists():
        raise not_found("Report file")
    filename = f"policylens-{report.report_type}-report-v{report.version or 1}.pdf"
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=filename,
    )


@router.delete("/{report_id}", status_code=204)
async def delete_report_endpoint(
    report_id: str = GUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = await report_service.get_owned_report(
        db, report_id=report_id, owner_id=current_user.id
    )
    await report_service.delete_report(db, report=report)
    return None
