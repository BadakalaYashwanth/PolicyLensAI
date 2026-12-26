"""Text cleaning/normalization (Step 4 §7).

Normalization touches ONLY whitespace, control characters, and words broken
by line-end hyphenation. It never removes or alters negation words,
exceptions, amounts, percentages, dates, clause numbering, or punctuation —
insurance wording is meaning-sensitive. The original extracted text is
always retained unchanged alongside the normalized text.
"""

import re
import unicodedata

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HYPHEN_BREAK = re.compile(r"([A-Za-z])-\n([A-Za-z])")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")


def clean_line(line: str) -> str:
    line = _CONTROL.sub("", line)
    return _MULTI_SPACE.sub(" ", line).strip()


def normalize_page_text(original: str) -> tuple[str, list[str], list[str]]:
    """Return (normalized_text, normalized_lines, original_lines).

    Line alignment is preserved 1:1 for clause segmentation evidence.
    """
    text = unicodedata.normalize("NFC", original)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    original_lines = text.split("\n")
    normalized_lines = [clean_line(line) for line in original_lines]

    # Re-join wrapped lines into paragraphs; blank lines split paragraphs.
    paragraphs: list[str] = []
    current: list[str] = []
    for line in normalized_lines:
        if line:
            current.append(line)
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs), normalized_lines, original_lines


def strip_repeated_header_footer_lines(
    normalized_lines_per_page: list[list[str]],
) -> list[list[str]]:
    """Remove lines repeated on most pages (headers/footers/page furniture).

    Operates on normalized lines only (originals untouched). A line is
    removed only when it appears on at least half of pages (min 3 pages)
    AND is short furniture-like text — content lines are preserved.
    """
    page_count = len(normalized_lines_per_page)
    if page_count < 3:
        return normalized_lines_per_page
    from collections import Counter

    counts: Counter[str] = Counter()
    for lines in normalized_lines_per_page:
        for line in {ln for ln in lines if ln}:
            counts[line] += 1
    furniture = {
        line
        for line, n in counts.items()
        if n >= max(3, page_count // 2) and len(line) <= 80
    }
    if not furniture:
        return normalized_lines_per_page
    return [
        [ln for ln in lines if ln not in furniture]
        for lines in normalized_lines_per_page
    ]


def rebuild_normalized_text(lines: list[str]) -> str:
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        if line:
            current.append(line)
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs)
