"""OCR fallback for scanned pages using Tesseract via pytesseract (Step 4 §6).

Selection rationale (docs/ocr-implementation.md): Tesseract is local/free,
mature for English, and its `eng` data ships by default; Indic language packs
(`tel`, `hin`, …) can be added for Step 14 without code changes. PaddleOCR
was rejected for Step 4 due to heavier install/GPU-oriented footprint.

OCR confidence is recorded as extraction metadata only — it is never treated
as factual correctness. If the Tesseract binary is unavailable, pages are
marked `needs_ocr` instead of failing the whole document.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings

logger = logging.getLogger("policylens.pdf.ocr")


class OcrUnavailable(Exception):
    pass


@dataclass
class OcrResult:
    text: str
    engine: str
    language: str
    confidence: float | None


@lru_cache(maxsize=1)
def tesseract_available() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001 - missing binary/library is expected in some envs
        return False


def ocr_page(page, dpi: int | None = None) -> OcrResult:
    """OCR one PyMuPDF page. Raises OcrUnavailable when not usable."""
    settings = get_settings()
    if not settings.ocr_enabled:
        raise OcrUnavailable("OCR is disabled by configuration.")
    if not tesseract_available():
        raise OcrUnavailable("Tesseract engine is not available in this environment.")

    import pytesseract
    from PIL import Image

    zoom = (dpi or settings.ocr_dpi) / 72.0
    pix = page.get_pixmap(matrix=pymupdf_matrix(zoom))
    image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    data = pytesseract.image_to_data(
        image, lang=settings.ocr_language, output_type=pytesseract.Output.DICT
    )
    words: list[str] = []
    confidences: list[float] = []
    for text, conf in zip(data.get("text", []), data.get("conf", []), strict=False):
        if text and text.strip():
            words.append(text)
            try:
                value = float(conf)
            except (TypeError, ValueError):
                continue
            if value >= 0:
                confidences.append(value)
    confidence = (
        round(sum(confidences) / len(confidences), 2) if confidences else None
    )
    logger.info("ocr.page_done words=%s confidence=%s", len(words), confidence)
    return OcrResult(
        text="\n".join(words),
        engine=f"tesseract ({settings.ocr_language})",
        language=settings.ocr_language,
        confidence=confidence,
    )


def pymupdf_matrix(zoom: float):
    try:
        import pymupdf
    except ImportError:  # pragma: no cover
        import fitz as pymupdf  # type: ignore
    return pymupdf.Matrix(zoom, zoom)
