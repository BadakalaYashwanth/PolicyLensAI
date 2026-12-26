"""Text preprocessing for classification (shared train/inference).

Deliberately conservative: unicode-normalize and collapse whitespace only.
Negation words (not/no/never/none/without/unless/except) are SEMANTIC in
insurance clauses and must never be stop-word removed; the TF-IDF config
therefore uses stop_words=None.
"""

import re
import unicodedata

_WS = re.compile(r"\s+")


def normalize_clause_text(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    return _WS.sub(" ", text).strip()
