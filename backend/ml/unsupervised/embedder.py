"""Modular text embedding generator for unsupervised document categorization.

Prefers `sentence-transformers` with a multilingual model
(`paraphrase-multilingual-MiniLM-L12-v2`) when installed. Falls back cleanly
to a pure scikit-learn multilingual TF-IDF + L2-normalized embedding matrix
(combining word n-grams and character n-grams for Indian-script support) when
PyTorch / sentence-transformers is not installed in the environment.
"""

from __future__ import annotations

import logging
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

logger = logging.getLogger("policylens.unsupervised.embedder")

DEFAULT_ST_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


class DocumentEmbedder:
    """Generates L2-normalized dense embeddings for multilingual documents."""

    def __init__(self, model_name: str = DEFAULT_ST_MODEL, prefer_st: bool = True):
        self.model_name = model_name
        self._st_model = None
        self.backend = "tfidf_multilingual"

        if prefer_st:
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._st_model = SentenceTransformer(model_name)
                self.backend = f"sentence_transformers:{model_name}"
                logger.info("Using SentenceTransformer backend: %s", model_name)
            except Exception as exc:  # noqa: BLE001 - graceful fallback
                logger.info(
                    "SentenceTransformer unavailable (%s); using multilingual TF-IDF fallback.",
                    type(exc).__name__,
                )

        # Shared TF-IDF vectorizer for fallback embeddings & keyword extraction.
        self._word_vectorizer = TfidfVectorizer(
            lowercase=True,
            strip_accents=None,
            ngram_range=(1, 2),
            max_features=4000,
            sublinear_tf=True,
            token_pattern=r"(?u)\b\w\w+\b",
        )
        self._char_vectorizer = TfidfVectorizer(
            lowercase=True,
            analyzer="char_wb",
            ngram_range=(3, 5),
            max_features=3000,
            sublinear_tf=True,
        )

    def embed_with_tfidf(self, texts: Sequence[str], fit: bool = True) -> np.ndarray:
        """Compute L2-normalized sparse-to-dense multilingual TF-IDF embeddings."""
        cleaned = [t if t and t.strip() else "empty document" for t in texts]
        if fit:
            w_mat = self._word_vectorizer.fit_transform(cleaned)
            c_mat = self._char_vectorizer.fit_transform(cleaned)
        else:
            w_mat = self._word_vectorizer.transform(cleaned)
            c_mat = self._char_vectorizer.transform(cleaned)

        from scipy.sparse import hstack

        combined = hstack([w_mat, c_mat]).tocsr()
        combined = normalize(combined, norm="l2", axis=1)
        return combined.toarray().astype(np.float32)

    def embed(self, texts: Sequence[str], fit_tfidf: bool = True) -> np.ndarray:
        """Generate L2-normalized embeddings for a sequence of texts."""
        cleaned = [t if t and t.strip() else "empty document" for t in texts]
        if self._st_model is not None:
            vecs = self._st_model.encode(
                cleaned,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            return np.asarray(vecs, dtype=np.float32)
        return self.embed_with_tfidf(cleaned, fit=fit_tfidf)

    def extract_keywords(self, text: str, top_k: int = 8) -> list[str]:
        """Extract top TF-IDF weighted keywords from a single document."""
        if not text or not text.strip():
            return []
        vec = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
            max_features=500,
            sublinear_tf=True,
            token_pattern=r"(?u)\b[a-zA-Z\u0900-\u097F\u0C00-\u0C7F\u0B80-\u0BFF\u0C80-\u0CFF\u0D00-\u0D7F]{3,}\b",
        )
        try:
            mat = vec.fit_transform([text])
        except ValueError:
            return []
        scores = mat.toarray()[0]
        names = vec.get_feature_names_out()
        top_idx = np.argsort(scores)[::-1][:top_k]
        return [str(names[i]) for i in top_idx if scores[i] > 0]
