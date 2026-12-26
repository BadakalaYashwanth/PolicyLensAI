"""Document-scoped evidence retrieval (Step 6 §6).

AUDIT NOTE: no ChromaDB / sentence-transformers infrastructure existed in
this repository despite earlier plans mentioning it (nothing installed, no
vector store configured). Rather than fabricate a vector DB, this retriever
indexes ONLY the current document's extracted clauses with TF-IDF cosine
similarity (scikit-learn, already a Step 5 dependency). It satisfies the
Step 6 contract — correct-document filtering by construction, preserved
page/clause references, original excerpts, diagnostics — and its interface
(`retrieve`, `related`, `resolve_cross_references`) is the swap point for a
future embedding-backed implementation. Similarity scores are ranking
signals only, never proof of relevance or correctness.
"""

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.insurance_analysis.context import AnalysisContext, ClauseContext

_CROSS_REF_RE = re.compile(r"clause\s+([0-9]+(?:\.[0-9]+)*)", re.I)

# Step 8: hybrid retrieval metadata. Versioned honestly — this is TF-IDF
# lexical retrieval, not embedding search.
EMBEDDING_MODEL_VERSION = "tfidf-word1-2-v1"

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "does", "do", "did", "what",
    "how", "when", "where", "which", "who", "this", "that", "it", "its", "in",
    "on", "of", "to", "for", "and", "or", "under", "policy", "policies",
}
_NUMERIC_TOKEN_RE = re.compile(r"(?:rs\.?|inr|₹)?\s*\d[\d,]*(?:\.\d+)?\s*(?:%|days?|months?|years?|hours?)?", re.I)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9%]+", (text or "").lower()) if len(t) > 2 and t not in _STOPWORDS}


class DocumentRagRetriever:
    def __init__(self, ctx: AnalysisContext, sections: dict[str, str] | None = None):
        self.ctx = ctx
        self.sections = sections or {}
        self._vectorizer = None
        self._matrix = None
        texts = [c.clause.normalized_text or c.clause.original_text or "" for c in ctx.clauses]
        if texts and any(texts):
            self._vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
            try:
                self._matrix = self._vectorizer.fit_transform(texts)
            except ValueError:
                self._vectorizer = None
                self._matrix = None

    # -- diagnostics ---------------------------------------------------------
    def diagnostics(self, extra: dict | None = None) -> dict:
        diag = {
            "documents_searched": 1,
            "clauses_indexed": len(self.ctx.clauses),
            "method": "tfidf_cosine_document_scoped",
        }
        if extra:
            diag.update(extra)
        return diag

    def _hit(self, cc: ClauseContext, score: float) -> dict:
        return {
            "clause_id": cc.clause.id,
            "page_number": cc.clause.page_number,
            "excerpt": cc.clause.original_text,
            "score": round(float(score), 4),
            "labels": cc.labels,
            # Step 8 retrieval metadata (§2)
            "document_id": self.ctx.document.id,
            "analysis_id": self.ctx.analysis.id,
            "section_name": self.sections.get(getattr(cc.clause, "section_id", "") or ""),
            "clause_category": cc.labels[0] if cc.labels else None,
            "embedding_model_version": EMBEDDING_MODEL_VERSION,
        }

    def hybrid_retrieve(
        self,
        query: str,
        top_k: int = 5,
        intent_label: str | None = None,
    ) -> list[dict]:
        """Hybrid retrieval (Step 8 §2): TF-IDF cosine + keyword overlap +
        exact-number boost + intent-label boost.

        Exact amounts/percentages/durations in the question must match the
        clause text to earn the numeric boost — semantic similarity alone
        is never trusted for numerical questions.
        """
        if not self.ctx.clauses or not query.strip():
            return []
        q_tokens = _tokens(query)
        q_numbers = {
            re.sub(r"\s+", "", m.group(0).lower())
            for m in _NUMERIC_TOKEN_RE.finditer(query)
            if any(ch.isdigit() for ch in m.group(0))
        }

        tfidf_scores = [0.0] * len(self.ctx.clauses)
        if self._vectorizer is not None and self._matrix is not None:
            q = self._vectorizer.transform([query])
            tfidf_scores = [float(s) for s in cosine_similarity(q, self._matrix).ravel()]

        scored: list[tuple[float, int]] = []
        for i, cc in enumerate(self.ctx.clauses):
            text = cc.clause.original_text or ""
            c_tokens = _tokens(text)
            overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1) if q_tokens else 0.0
            score = tfidf_scores[i] + 0.35 * overlap
            if q_numbers:
                c_numbers = {
                    re.sub(r"\s+", "", m.group(0).lower()) for m in _NUMERIC_TOKEN_RE.finditer(text)
                }
                if q_numbers & c_numbers:
                    score += 0.5
            if intent_label and cc.has_label(intent_label):
                score += 0.25
            if score > 0:
                scored.append((score, i))

        scored.sort(reverse=True)
        return [self._hit(self.ctx.clauses[i], s) for s, i in scored[:top_k]]

    # -- retrieval ------------------------------------------------------------
    def retrieve(self, query: str, top_k: int = 5, exclude_clause_ids: set[str] | None = None) -> list[dict]:
        if self._vectorizer is None or self._matrix is None or not query.strip():
            return []
        exclude = exclude_clause_ids or set()
        q = self._vectorizer.transform([query])
        scores = cosine_similarity(q, self._matrix).ravel()
        ranked = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)
        hits = []
        for i in ranked:
            cc = self.ctx.clauses[i]
            if cc.clause.id in exclude:
                continue
            if float(scores[i]) <= 0:
                continue
            hits.append(self._hit(cc, scores[i]))
            if len(hits) >= top_k:
                break
        return hits

    def related(self, clause_id: str, top_k: int = 3) -> list[dict]:
        """Clauses most similar to the given clause (exceptions/definitions)."""
        idx = next((i for i, c in enumerate(self.ctx.clauses) if c.clause.id == clause_id), None)
        if idx is None or self._matrix is None:
            return []
        scores = cosine_similarity(self._matrix[idx], self._matrix).ravel()
        ranked = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)
        hits = []
        for i in ranked:
            if i == idx:
                continue
            if float(scores[i]) <= 0:
                continue
            hits.append(self._hit(self.ctx.clauses[i], scores[i]))
            if len(hits) >= top_k:
                break
        return hits

    def resolve_cross_references(self, cc: ClauseContext) -> list[dict]:
        """Resolve 'Clause X.Y' references in text to stored clauses."""
        by_number = {
            c.clause.clause_number: c for c in self.ctx.clauses if c.clause.clause_number
        }
        found = []
        seen = set()
        for m in _CROSS_REF_RE.finditer(cc.text):
            number = m.group(1)
            target = by_number.get(number)
            if target is not None and target.clause.id not in seen and target.clause.id != cc.clause.id:
                seen.add(target.clause.id)
                found.append(self._hit(target, 1.0))
        return found
