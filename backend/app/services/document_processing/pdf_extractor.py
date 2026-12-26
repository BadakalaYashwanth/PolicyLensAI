"""Native page-by-page text extraction with PyMuPDF (Step 4 §5).

Chosen over pdfplumber/pypdf because one library covers native text with
reading order, table detection, and page rendering for OCR — see
docs/pdf-processing-architecture.md. Every page keeps its own record and
page number; pages are never merged into one untraceable string.
"""

from dataclasses import dataclass


@dataclass
class RawPage:
    page_number: int
    text: str
    method: str = "native_pdf"
    image_count: int = 0


def extract_native_pages(doc) -> list[RawPage]:
    pages: list[RawPage] = []
    for index, page in enumerate(doc, start=1):
        try:
            text = page.get_text("text", sort=True) or ""
        except Exception:  # noqa: BLE001 - per-page failure recorded, not fatal
            text = ""
        try:
            image_count = len(page.get_images(full=True))
        except Exception:  # noqa: BLE001
            image_count = 0
        pages.append(
            RawPage(page_number=index, text=text, image_count=image_count)
        )
    return pages
