"""Table extraction with PyMuPDF find_tables (Step 4 §11).

Ragged/unreliable structures are stored with validation_status=needs_review
and are never promoted into structured policy fields.
"""

from dataclasses import dataclass


@dataclass
class TableDraft:
    page_number: int
    title: str | None
    headers: list[str] | None
    rows: list[list[str]]
    original_text: str
    validation_status: str


def _clean_cell(value) -> str:
    return " ".join(str(value or "").split())


def extract_tables(doc) -> list[TableDraft]:
    tables: list[TableDraft] = []
    for page_index, page in enumerate(doc, start=1):
        try:
            found = page.find_tables()
        except Exception:  # noqa: BLE001 - table detection is best-effort
            continue
        page_lines = [
            ln.strip() for ln in (page.get_text("text") or "").split("\n") if ln.strip()
        ]
        for table in found.tables:
            try:
                raw_rows = table.extract() or []
            except Exception:  # noqa: BLE001
                continue
            rows = [[_clean_cell(c) for c in row] for row in raw_rows if row]
            rows = [r for r in rows if any(r)]
            if len(rows) < 2:
                continue
            width = len(rows[0])
            ragged = any(len(r) != width for r in rows) or width < 2
            title = page_lines[0] if page_lines and len(page_lines[0]) <= 80 else None
            tables.append(
                TableDraft(
                    page_number=page_index,
                    title=title,
                    headers=rows[0],
                    rows=rows[1:],
                    original_text="\n".join(" | ".join(r) for r in rows),
                    validation_status="needs_review" if ragged else "ok",
                )
            )
    return tables
