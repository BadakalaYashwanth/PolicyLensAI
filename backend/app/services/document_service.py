"""Document service: validation, creation, ownership-scoped queries.

Validation never trusts the browser: extension, declared MIME, actual PDF
signature (%PDF-), emptiness, and size are all checked server-side. Duplicate
content per owner (same SHA-256) is rejected with 409.
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ApiError, conflict, not_found, validation_failed
from app.database.models.document import Document
from app.services import storage_service

logger = logging.getLogger("policylens.documents")

PDF_SIGNATURE = b"%PDF-"
PDF_MIME = "application/pdf"


def validate_pdf_upload(filename: str, content_type: str | None, data: bytes) -> None:
    if not data:
        raise validation_failed("The uploaded file is empty.")
    if not filename.lower().endswith(".pdf"):
        raise validation_failed("Only PDF documents are accepted.")
    if content_type is not None and content_type != PDF_MIME and content_type != "":
        # Block clearly-wrong types; signature below is the real authority.
        raise ApiError(422, "invalid_mime_type", "Only PDF documents are accepted.")
    if not data.startswith(PDF_SIGNATURE):
        raise ApiError(
            422, "invalid_pdf_signature", "The file is not a valid PDF document."
        )
    limit = get_settings().max_upload_bytes
    if len(data) > limit:
        raise ApiError(
            413,
            "file_too_large",
            f"The file exceeds the maximum allowed size of {get_settings().max_upload_mb} MB.",
        )


async def create_document(
    db: AsyncSession, *, owner_id: str, filename: str, content_type: str | None, data: bytes
) -> Document:
    validate_pdf_upload(filename, content_type, data)

    import hashlib

    file_hash = hashlib.sha256(data).hexdigest()
    existing = await db.scalar(
        select(Document).where(
            Document.owner_id == owner_id,
            Document.file_hash == file_hash,
            Document.deleted_at.is_(None),
        )
    )
    if existing is not None:
        raise conflict(
            "duplicate_document",
            "This document has already been uploaded. Open it from My Policies instead.",
        )

    document = Document(
        owner_id=owner_id,
        original_filename=storage_service.safe_display_filename(filename),
        storage_key="",  # replaced below once the id exists
        file_size=len(data),
        mime_type=PDF_MIME,
        file_hash=file_hash,
    )
    db.add(document)
    await db.flush()  # assigns document.id

    storage_key, _ = storage_service.save_pdf(document.id, data)
    document.storage_key = storage_key
    await db.flush()
    logger.info(
        "document.uploaded owner=%s document=%s size=%s", owner_id, document.id, len(data)
    )
    return document


async def get_owned_document(
    db: AsyncSession, *, document_id: str, owner_id: str
) -> Document:
    """Return the document or 404 (404 also for other users' docs: no leakage)."""
    document = await db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.owner_id == owner_id,
            Document.deleted_at.is_(None),
        )
    )
    if document is None:
        raise not_found("Document")
    return document


async def list_documents(
    db: AsyncSession,
    *,
    owner_id: str,
    page: int,
    page_size: int,
    status: str | None,
    search: str | None,
    sort: str,
) -> tuple[list[Document], int]:
    filters = [Document.owner_id == owner_id, Document.deleted_at.is_(None)]
    if status:
        filters.append(Document.processing_status == status)
    if search:
        filters.append(Document.original_filename.ilike(f"%{search}%"))

    total = await db.scalar(select(func.count()).select_from(Document).where(*filters))
    order = Document.uploaded_at.asc() if sort == "asc" else Document.uploaded_at.desc()
    rows = await db.scalars(
        select(Document)
        .where(*filters)
        .order_by(order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(rows), int(total or 0)
