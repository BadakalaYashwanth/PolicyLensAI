"""Clause segmentation (Step 4 §9) — deterministic, meaning-preserving.

Clauses start at numbered markers, bullets, or paragraph breaks. Lines are
never split inside a sentence, so conditions carrying exceptions/negations
(e.g. "Expenses are not covered unless …") always stay in one clause.
Categories here are *preliminary structural labels* only; ML classification
is Step 5.
"""

import re
from dataclasses import dataclass

from app.services.document_processing.section_detector import (
    _is_heading_like,
    classify_heading,
)

_NUMBERED = re.compile(r"^\s*(\d+(?:\.\d+){0,2})[.)]?\s+(.+)$")
_CLAUSE_WORD = re.compile(r"^\s*Clause\s+(\d+(?:\.\d+){0,2})[.)]?\s*[:\-]?\s*(.+)$", re.I)
_BULLET = re.compile(r"^\s*[•\-\u2013*]\s+(.+)$")

CATEGORY_KEYWORDS: list[tuple[str, list[str]]] = [
    ("waiting_period", ["waiting period"]),
    ("definition", ["means", "shall mean", "refers to"]),
    ("exclusion", ["not covered", "excluded", "exclusion"]),
    ("premium", ["premium"]),
    ("renewal", ["renew"]),
    ("claim_condition", ["claim"]),
    ("limitation", ["sub-limit", "sublimit", "limit of", "limited to", "maximum"]),
    ("benefit", ["shall be covered", "will pay", "benefit", "reimburse"]),
    ("coverage", ["covered", "coverage"]),
]


@dataclass
class ClauseDraft:
    clause_number: str | None
    parent_clause_number: str | None
    category: str
    original_text: str
    normalized_text: str
    page_number: int
    section_title: str
    section_category: str
    char_start: int | None
    char_end: int | None
    segmentation_method: str


def _preliminary_category(text: str, section_category: str) -> str:
    lowered = text.lower()
    for category, keywords in CATEGORY_KEYWORDS:
        if any(k in lowered for k in keywords):
            return category
    section_map = {
        "exclusions": "exclusion",
        "waiting_periods": "waiting_period",
        "definitions": "definition",
        "premium": "premium",
        "renewal": "renewal",
        "claim_procedures": "claim_condition",
        "coverage": "coverage",
        "benefits": "benefit",
        "limitations": "limitation",
        "sub_limits": "limitation",
        "copayment": "limitation",
        "deductibles": "limitation",
    }
    return section_map.get(section_category, "other")


def _parent(number: str | None) -> str | None:
    if number and "." in number:
        return number.rsplit(".", 1)[0]
    return None


def segment_clauses(pages) -> list[ClauseDraft]:
    clauses: list[ClauseDraft] = []
    current_section_title = "Preamble / Unclassified"
    current_section_category = "unclassified"

    # Buffer entries: (normalized_line, original_line, page_number, page_text)
    buffer: list[tuple[str, str, int, str]] = []
    buffer_number: str | None = None
    buffer_method = "paragraph"

    def flush() -> None:
        nonlocal buffer, buffer_number, buffer_method
        if not buffer:
            return
        normalized = " ".join(ln for ln, _, _, _ in buffer).strip()
        original = "\n".join(orig for _, orig, _, _ in buffer).strip()
        if normalized:
            first_page_number = buffer[0][2]
            page_text = buffer[0][3]
            pos = page_text.find(normalized[:60]) if normalized else -1
            category = _preliminary_category(normalized, current_section_category)
            clauses.append(
                ClauseDraft(
                    clause_number=buffer_number,
                    parent_clause_number=_parent(buffer_number),
                    category=category,
                    original_text=original,
                    normalized_text=normalized,
                    page_number=first_page_number,
                    section_title=current_section_title,
                    section_category=current_section_category,
                    char_start=pos if pos >= 0 else None,
                    char_end=(pos + len(normalized)) if pos >= 0 else None,
                    segmentation_method=buffer_method,
                )
            )
        buffer = []
        buffer_number = None
        buffer_method = "paragraph"

    for page in pages:
        orig_lines = page.original_lines
        for idx, line in enumerate(page.normalized_lines):
            original_line = orig_lines[idx] if idx < len(orig_lines) else line
            if not line:
                flush()
                continue
            if _is_heading_like(line):
                flush()
                current_section_title = line
                current_section_category = classify_heading(line)
                continue

            # Schedule-style "Label: value" lines each form their own clause
            # so label extraction captures exactly one value per clause.
            if buffer and re.match(r"^[A-Z][A-Za-z ]{2,40}:\s+\S", line):
                flush()

            numbered = _NUMBERED.match(line) or _CLAUSE_WORD.match(line)
            bullet = _BULLET.match(line)
            if numbered:
                flush()
                buffer_number = numbered.group(1)
                buffer_method = "numbered_clause"
                buffer.append((numbered.group(2).strip(), original_line.strip(), page.page_number, page.normalized_text))
            elif bullet:
                flush()
                buffer_method = "bullet"
                buffer.append((bullet.group(1).strip(), original_line.strip(), page.page_number, page.normalized_text))
            else:
                if buffer_number is not None and buffer_method == "paragraph":
                    buffer_method = "paragraph"
                buffer.append((line, original_line.strip(), page.page_number, page.normalized_text))
    flush()
    return clauses
