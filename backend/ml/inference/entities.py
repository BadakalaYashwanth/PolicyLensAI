"""Deterministic entity extraction from clause text (Step 5, Task B).

Regex/context rules only — precise for clearly formatted values, and every
entity preserves its exact span in the original clause text. Ambiguous
phrases are returned verbatim (never converted to invented numbers).
ML token-classification NER is a documented later upgrade;
see docs/ml-model-limitations.md.
"""

import re

DISEASES = [
    "gall bladder stones", "prostate disorders", "knee replacement",
    "hip replacement", "heart disease", "kidney stone", "cataract",
    "hernia", "piles", "sinusitis", "tonsillitis", "appendicitis",
    "gall bladder", "prostate", "diabetes", "hypertension", "asthma",
    "arthritis", "gastritis", "migraine", "epilepsy", "cancer",
]

_MONEY_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*\d+(?:,\d+)*(?:\.\d{1,2})?", re.I)
_PERCENT_RE = re.compile(r"\d+(?:\.\d+)?\s*%")
_DUR_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:days?|weeks?|months?|years?)", re.I)
_DATE_RE = re.compile(
    r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b"
    r"|\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b",
    re.I,
)
_AGE_RE = re.compile(
    r"(?:age\s*(?:limit\s*)?(?:of\s*)?|above\s+|below\s+|aged\s+|up to\s+age\s+)(\d{1,3}\s*(?:years?)?)",
    re.I,
)


def _context_before(text: str, start: int, window: int = 48) -> str:
    return text[max(0, start - window):start].lower()


def _overlaps(span, spans) -> bool:
    s, e = span
    return any(s < e2 and s2 < e for s2, e2 in spans)


def extract_entities_from_text(text: str) -> list[dict]:
    """Extract entities with exact spans. Each: {type, value, start, end}."""
    if not text or not text.strip():
        return []
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def add(type_: str, m: re.Match, group: int = 0) -> None:
        span = (m.start(group), m.end(group))
        if _overlaps(span, taken):
            return
        taken.append(span)
        found.append(
            {"type": type_, "value": m.group(group), "start": span[0], "end": span[1]}
        )

    # Dates first (specific), then diseases, ages.
    for m in _DATE_RE.finditer(text):
        add("DATE", m)
    lowered = text.lower()
    for disease in DISEASES:
        for m in re.finditer(re.escape(disease), lowered):
            add("DISEASE", m)
    for m in _AGE_RE.finditer(text):
        add("AGE", m, group=1)

    # Money with contextual typing.
    for m in _MONEY_RE.finditer(text):
        ctx = _context_before(text, m.start())
        after = text[m.end():m.end() + 24].lower()
        if "deductible" in ctx:
            add("DEDUCTIBLE", m)
        elif ctx.rstrip().endswith("first") and ("of every" in after or "of each" in after):
            add("DEDUCTIBLE", m)
        elif any(k in ctx for k in ("sub-limit", "sub limit", "premium", "room rent")) or "per day" in after:
            add("MONEY", m)
        elif any(k in ctx for k in ("sum insured", "coverage", "limit", "up to", "maximum", "cover amount", "shall not exceed", "benefit of")):
            add("COVERAGE_LIMIT", m)
        else:
            add("MONEY", m)

    # Durations: waiting-period and claim-deadline contexts win over generic.
    for m in _DUR_RE.finditer(text):
        ctx = _context_before(text, m.start(), window=64) + " " + text[m.end():m.end()+24].lower()
        before = _context_before(text, m.start(), window=64)
        if (
            "waiting" in ctx
            or before.rstrip().endswith(("first", "opening", "initial"))
            or "have elapsed" in ctx
        ):
            add("WAITING_PERIOD", m)
        elif any(k in ctx for k in ("within", "notify", "deadline", "submit", "intimate")):
            add("CLAIM_DEADLINE", m)
        else:
            add("DURATION", m)

    for m in _PERCENT_RE.finditer(text):
        add("PERCENTAGE", m)

    found.sort(key=lambda e: (e["start"], e["end"]))
    return found
