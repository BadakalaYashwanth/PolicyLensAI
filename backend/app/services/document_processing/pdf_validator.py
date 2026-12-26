"""PDF validation (Step 4 §4). Encrypted/corrupt PDFs fail gracefully with
safe error codes — protection is never bypassed."""

import logging

try:
    import pymupdf
except ImportError:  # pragma: no cover - pymupdf is a declared dependency
    import fitz as pymupdf  # type: ignore

from app.core.config import get_settings

logger = logging.getLogger("policylens.pdf.validator")


class PipelineError(Exception):
    """Safe, client-facing pipeline failure (code + message only)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def open_pdf(path) -> "pymupdf.Document":
    settings = get_settings()
    try:
        doc = pymupdf.open(path)
    except Exception:  # noqa: BLE001 - malformed input must not crash the worker
        logger.warning("pdf.open_failed")
        raise PipelineError(
            "pdf_corrupt", "The document could not be read as a valid PDF."
        ) from None

    if doc.needs_pass:
        doc.close()
        raise PipelineError(
            "pdf_encrypted",
            "This PDF is password-protected or encrypted and cannot be processed.",
        )
    page_count = doc.page_count
    if page_count == 0:
        doc.close()
        raise PipelineError(
            "pdf_no_pages", "The document contains no pages to process."
        )
    if page_count > settings.max_pages:
        doc.close()
        raise PipelineError(
            "pdf_too_many_pages",
            f"The document has more than the maximum supported {settings.max_pages} pages.",
        )
    return doc
