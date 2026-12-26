"""Document section detection (Step 4 §8) — heading heuristics, no ML.

A heading line is short, terminal-punctuation-free text that is numbered,
ALL-CAPS, Title Case, or matches a known insurance category. Anything the
detector cannot classify is preserved under an `unclassified` section —
content is never discarded because a heading was unclear.
"""

import re
from dataclasses import dataclass

# category -> keyword patterns (matched case-insensitively against headings)
CATEGORY_PATTERNS: dict[str, list[str]] = {
    "policy_schedule": ["policy schedule", "schedule of benefits"],
    "definitions": ["definitions", "meaning of"],
    "coverage": ["coverage", "what is covered", "insured benefits"],
    "benefits": ["benefits", "benefit schedule"],
    "exclusions": ["exclusions", "not covered"],
    "waiting_periods": ["waiting period"],
    "limitations": ["limitations", "limits of liability"],
    "copayment": ["co-payment", "copayment", "co payment"],
    "deductibles": ["deductible"],
    "sub_limits": ["sub-limit", "sublimit", "during hospitalization limits"],
    "claim_procedures": ["claim procedure", "how to claim", "claims procedure"],
    "renewal": ["renewal"],
    "cancellation": ["cancellation", "termination"],
    "conditions": ["conditions", "terms and conditions", "general conditions"],
    "general_terms": ["general terms", "general provisions"],
    "grievance_redressal": ["grievance", "complaint"],
}

_NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+){0,2}\s+[A-Za-z].{1,70}$")


@dataclass
class SectionDraft:
    title: str
    category: str
    start_page: int
    end_page: int  # filled in after scan
    detection_method: str = "heading_keywords"


def classify_heading(title: str) -> str:
    lowered = title.lower()
    for category, keywords in CATEGORY_PATTERNS.items():
        if any(k in lowered for k in keywords):
            return category
    return "unclassified"


def _is_heading_like(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 80:
        return False
    if line.endswith((".", ",", ";", ":")):
        return False
    # Schedule-style "Label: value" lines are content, never headings —
    # otherwise Title-Case label lines would be swallowed as section titles.
    if re.match(r"^[A-Za-z][A-Za-z ]{2,40}:\s+\S", line):
        return False
    if _NUMBERED_HEADING.match(line):
        return True
    letters = [c for c in line if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) >= 4:
        return True
    # Title Case short lines (most words capitalised)
    words = [w for w in line.split() if w]
    if 1 <= len(words) <= 8 and sum(1 for w in words if w[:1].isupper()) >= max(
        1, (len(words) + 1) // 2
    ):
        return True
    return False


def detect_sections(pages) -> list[SectionDraft]:
    """Scan normalized lines; return ordered sections covering the document."""
    sections: list[SectionDraft] = [
        SectionDraft(
            title="Preamble / Unclassified",
            category="unclassified",
            start_page=pages[0].page_number if pages else 1,
            end_page=pages[-1].page_number if pages else 1,
        )
    ]
    last_page = sections[0].start_page
    for page in pages:
        last_page = page.page_number
        for line in page.normalized_lines:
            if _is_heading_like(line) and classify_heading(line) != "unclassified":
                title = re.sub(r"^\d+(?:\.\d+){0,2}\s*", "", line).strip()
                if not title:
                    continue
                # Avoid duplicate consecutive headings for the same section
                if sections[-1].category == classify_heading(line) and sections[-1].title.lower() == title.lower():
                    continue
                sections[-1].end_page = page.page_number
                sections.append(
                    SectionDraft(
                        title=title,
                        category=classify_heading(line),
                        start_page=page.page_number,
                        end_page=page.page_number,
                    )
                )
    sections[-1].end_page = last_page
    return sections
