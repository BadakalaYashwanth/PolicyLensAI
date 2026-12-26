"""Per-page processing: native extraction → scanned detection → OCR → clean.

Produces PageDrafts holding BOTH original and normalized text.
Scanned-page rule: native text shorter than `ocr_min_text_chars` triggers an
OCR attempt (only when the page has images or is effectively empty);
native text is never silently replaced — method/status metadata records
exactly what happened per page.
"""

from dataclasses import dataclass, field

from app.core.config import get_settings
from app.services.document_processing import ocr_service
from app.services.document_processing.pdf_extractor import extract_native_pages
from app.services.document_processing.text_cleaner import (
    normalize_page_text,
    rebuild_normalized_text,
    strip_repeated_header_footer_lines,
)


@dataclass
class PageDraft:
    page_number: int
    original_text: str
    normalized_text: str
    normalized_lines: list[str] = field(default_factory=list)
    original_lines: list[str] = field(default_factory=list)
    extraction_method: str = "native_pdf"
    extraction_status: str = "success"
    ocr_engine: str | None = None
    ocr_language: str | None = None
    ocr_confidence: float | None = None
    error_message: str | None = None

    @property
    def char_count(self) -> int:
        return len(self.normalized_text)


def process_pages(doc) -> list[PageDraft]:
    settings = get_settings()
    raw_pages = extract_native_pages(doc)
    drafts: list[PageDraft] = []

    for raw in raw_pages:
        text = raw.text
        method = "native_pdf"
        status = "success"
        ocr_engine = ocr_language = error_message = None
        ocr_confidence = None
        native_len = len(text.strip())

        needs_ocr = native_len < settings.ocr_min_text_chars and (
            raw.image_count > 0 or native_len == 0
        )
        if needs_ocr:
            page = doc[raw.page_number - 1]
            try:
                result = ocr_service.ocr_page(page)
                if result.text.strip():
                    text = result.text
                    method = "ocr_tesseract"
                    status = "ocr_applied"
                    ocr_engine = result.engine
                    ocr_language = result.language
                    ocr_confidence = result.confidence
                else:
                    status = "ocr_failed"
                    error_message = "OCR produced no readable text for this page."
            except ocr_service.OcrUnavailable as exc:
                status = "needs_ocr"
                method = "native_pdf"
                error_message = (
                    "Scanned page requires OCR, which is unavailable in this "
                    f"environment ({exc})."
                )
        elif native_len < settings.ocr_min_text_chars:
            status = "low_text"

        normalized_text, norm_lines, orig_lines = normalize_page_text(text)
        drafts.append(
            PageDraft(
                page_number=raw.page_number,
                original_text=text,
                normalized_text=normalized_text,
                normalized_lines=norm_lines,
                original_lines=orig_lines,
                extraction_method=method,
                extraction_status=status,
                ocr_engine=ocr_engine,
                ocr_language=ocr_language,
                ocr_confidence=ocr_confidence,
                error_message=error_message,
            )
        )

    # Remove repeated header/footer furniture from normalized lines only.
    stripped = strip_repeated_header_footer_lines(
        [d.normalized_lines for d in drafts]
    )
    for draft, lines in zip(drafts, stripped, strict=False):
        if len(lines) != len(draft.normalized_lines):
            draft.normalized_lines = lines
            draft.normalized_text = rebuild_normalized_text(lines)
    return drafts
