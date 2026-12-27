"""Main Unsupervised Categorization Engine for PolicyLens AI.

Pipeline:
1. Generate multilingual embeddings (SentenceTransformers preferred, TF-IDF fallback).
2. Extract TF-IDF keywords for the document.
3. Compute cosine similarity against semantic descriptions of all insurance
   categories and document types.
4. Cluster documents with HDBSCAN (after UMAP / TruncatedSVD reduction) when
   a corpus is supplied — discovering groups without specifying k beforehand.
5. Assign category & calibrated confidence. Uncertain documents or weak outliers
   are NEVER forced into a wrong category; they are flagged as
   "Unknown / Unclassified Documents" with review_required=True.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from ml.unsupervised.categories import (
    DOCUMENT_TYPES,
    INSURANCE_CATEGORIES,
    OTHER_CATEGORY,
    UNKNOWN_CATEGORY,
)
from ml.unsupervised.clusterer import ClusterOutput, cluster_embeddings
from ml.unsupervised.embedder import DocumentEmbedder

logger = logging.getLogger("policylens.unsupervised.engine")

# Confidence calibration thresholds (tuned for cosine similarity).
HIGH_CONFIDENCE_THRESHOLD = 0.22
MEDIUM_CONFIDENCE_THRESHOLD = 0.12
UNKNOWN_SIMILARITY_THRESHOLD = 0.06
AMBIGUITY_MARGIN = 0.015


@dataclass
class CategorizationResult:
    insurance_category: str
    document_type: str
    confidence: float
    confidence_level: str  # high | medium | low | uncertain
    is_outlier: bool
    review_required: bool
    top_keywords: list[str]
    category_scores: dict[str, float]
    type_scores: dict[str, float]
    embedding: list[float]
    embedding_backend: str
    cluster_method: str
    cluster_index: int = -1
    explanation: str = ""


@dataclass
class ClusterSummary:
    cluster_index: int
    label: str
    document_indices: list[int]
    document_count: int
    top_keywords: list[str]
    avg_similarity: float
    centroid: list[float]
    is_new_category: bool = False
    category_scores: dict[str, float] = field(default_factory=dict)


def _calibrate_confidence(top_score: float, second_score: float, is_outlier: bool) -> tuple[float, str, bool]:
    """Map raw cosine similarity + margin into a calibrated [0, 1] confidence.

    Returns (confidence_score, confidence_level, review_required).
    """
    margin = max(0.0, top_score - second_score)
    # Smoothly scale cosine similarity (which is typically 0.0–0.5 for TF-IDF
    # and 0.1–0.85 for dense embeddings) into a human-interpretable 0–1 score.
    raw_conf = min(0.99, max(0.0, top_score * 2.2 + margin * 1.8))

    if top_score < UNKNOWN_SIMILARITY_THRESHOLD:
        return round(raw_conf, 4), "uncertain", True

    if margin < AMBIGUITY_MARGIN and top_score < HIGH_CONFIDENCE_THRESHOLD:
        return round(raw_conf, 4), "low", True

    if is_outlier and top_score < MEDIUM_CONFIDENCE_THRESHOLD:
        return round(raw_conf, 4), "low", True

    if top_score >= HIGH_CONFIDENCE_THRESHOLD and margin >= AMBIGUITY_MARGIN:
        return round(max(raw_conf, 0.72), 4), "high", False

    if top_score >= MEDIUM_CONFIDENCE_THRESHOLD:
        return round(max(raw_conf, 0.45), 4), "medium", False

    return round(raw_conf, 4), "low", True


class UnsupervisedCategorizer:
    """Unsupervised insurance PDF categorization engine."""

    def __init__(self, prefer_sentence_transformers: bool = True):
        self.embedder = DocumentEmbedder(prefer_st=prefer_sentence_transformers)
        self._cat_names = list(INSURANCE_CATEGORIES.keys())
        self._cat_texts = [INSURANCE_CATEGORIES[name] for name in self._cat_names]
        self._type_names = list(DOCUMENT_TYPES.keys())
        self._type_texts = [DOCUMENT_TYPES[name] for name in self._type_names]

    def _compute_similarities(
        self, doc_texts: list[str]
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Embed documents + category/type descriptions in a shared vector space.

        Returns (doc_embeddings, category_similarity_matrix, type_similarity_matrix).
        """
        all_texts = doc_texts + self._cat_texts + self._type_texts
        all_vecs = self.embedder.embed(all_texts, fit_tfidf=True)

        n_docs = len(doc_texts)
        n_cats = len(self._cat_texts)

        doc_vecs = all_vecs[:n_docs]
        cat_vecs = all_vecs[n_docs : n_docs + n_cats]
        type_vecs = all_vecs[n_docs + n_cats :]

        cat_sims = cosine_similarity(doc_vecs, cat_vecs)
        type_sims = cosine_similarity(doc_vecs, type_vecs)
        return doc_vecs, cat_sims, type_sims

    def categorize_single(
        self,
        text: str,
        filename: str = "",
        existing_centroids: dict[int, tuple[str, np.ndarray]] | None = None,
    ) -> CategorizationResult:
        """Categorize a single document without retraining the entire corpus."""
        combined_text = f"{filename}\n{text}".strip()
        if not combined_text:
            return CategorizationResult(
                insurance_category=UNKNOWN_CATEGORY,
                document_type="policy_document",
                confidence=0.0,
                confidence_level="uncertain",
                is_outlier=True,
                review_required=True,
                top_keywords=[],
                category_scores={name: 0.0 for name in self._cat_names},
                type_scores={name: 0.0 for name in self._type_names},
                embedding=[],
                embedding_backend=self.embedder.backend,
                cluster_method="none",
                cluster_index=-1,
                explanation="No readable text could be extracted from the document.",
            )

        doc_vecs, cat_sims, type_sims = self._compute_similarities([combined_text])
        doc_vec = doc_vecs[0]
        cat_row = cat_sims[0]
        type_row = type_sims[0]

        cat_scores = {
            name: round(float(score), 4)
            for name, score in sorted(
                zip(self._cat_names, cat_row), key=lambda x: x[1], reverse=True
            )
        }
        type_scores = {
            name: round(float(score), 4)
            for name, score in sorted(
                zip(self._type_names, type_row), key=lambda x: x[1], reverse=True
            )
        }

        ranked_cats = list(cat_scores.items())
        top_cat, top_score = ranked_cats[0]
        second_score = ranked_cats[1][1] if len(ranked_cats) > 1 else 0.0

        # Check continuous-learning cluster centroids if available and dimensions match.
        assigned_cluster = -1
        is_outlier = True
        if existing_centroids:
            best_sim = -1.0
            best_cluster = -1
            for cid, (_label, centroid) in existing_centroids.items():
                if centroid.shape == doc_vec.shape:
                    sim = float(
                        cosine_similarity(
                            doc_vec.reshape(1, -1), centroid.reshape(1, -1)
                        )[0, 0]
                    )
                    if sim > best_sim:
                        best_sim = sim
                        best_cluster = cid
            if best_sim >= MEDIUM_CONFIDENCE_THRESHOLD:
                assigned_cluster = best_cluster
                is_outlier = False

        confidence, conf_level, review_required = _calibrate_confidence(
            top_score, second_score, is_outlier
        )

        # Never force an uncertain document into a wrong category.
        if conf_level == "uncertain" or (
            top_score < UNKNOWN_SIMILARITY_THRESHOLD and top_cat != OTHER_CATEGORY
        ):
            assigned_category = UNKNOWN_CATEGORY
            explanation = (
                "Similarity to known insurance categories is too low to classify reliably. "
                "Marked as Unknown / Unclassified for manual review."
            )
        elif review_required:
            assigned_category = top_cat
            explanation = (
                f"Tentatively matched '{top_cat}' (confidence {confidence:.0%}), "
                "but similarity or margin is low. Review recommended."
            )
        else:
            assigned_category = top_cat
            explanation = (
                f"Matched '{top_cat}' via cosine similarity against semantic category "
                f"descriptions (confidence {confidence:.0%}, level: {conf_level})."
            )

        best_type = next(iter(type_scores.keys()))
        keywords = self.embedder.extract_keywords(combined_text, top_k=8)

        # Store a compact embedding snapshot (up to 128 floats) for persistence.
        compact_emb = [round(float(x), 5) for x in doc_vec[:128]]

        return CategorizationResult(
            insurance_category=assigned_category,
            document_type=best_type,
            confidence=confidence,
            confidence_level=conf_level,
            is_outlier=is_outlier,
            review_required=review_required,
            top_keywords=keywords,
            category_scores=cat_scores,
            type_scores=type_scores,
            embedding=compact_emb,
            embedding_backend=self.embedder.backend,
            cluster_method="incremental_centroid" if assigned_cluster >= 0 else "cosine_similarity",
            cluster_index=assigned_cluster,
            explanation=explanation,
        )

    def cluster_and_categorize(
        self,
        texts: list[str],
        filenames: list[str] | None = None,
        min_cluster_size: int = 2,
    ) -> tuple[list[CategorizationResult], list[ClusterSummary], ClusterOutput]:
        """Run full unsupervised clustering (UMAP/SVD + HDBSCAN) over a batch of texts."""
        if not texts:
            empty_out = ClusterOutput(
                labels=[],
                probabilities=[],
                method="none",
                reduction_method="none",
                n_clusters=0,
            )
            return [], [], empty_out

        names = filenames if filenames and len(filenames) == len(texts) else [""] * len(texts)
        combined = [f"{fn}\n{tx}".strip() for fn, tx in zip(names, texts)]

        doc_vecs, cat_sims, type_sims = self._compute_similarities(combined)
        cluster_out = cluster_embeddings(doc_vecs, min_cluster_size=min_cluster_size)

        # Summarize each discovered cluster and map to semantic category label.
        summaries: list[ClusterSummary] = []
        cluster_label_map: dict[int, str] = {}

        unique_ids = sorted({lbl for lbl in cluster_out.labels if lbl >= 0})
        for cid in unique_ids:
            indices = [i for i, lbl in enumerate(cluster_out.labels) if lbl == cid]
            centroid = np.mean(doc_vecs[indices], axis=0)
            avg_cat_sim = np.mean(cat_sims[indices], axis=0)
            scores_dict = {
                name: round(float(score), 4)
                for name, score in sorted(
                    zip(self._cat_names, avg_cat_sim), key=lambda x: x[1], reverse=True
                )
            }
            top_label, top_val = next(iter(scores_dict.items()))
            is_new = top_val < UNKNOWN_SIMILARITY_THRESHOLD
            label = f"Emerging Cluster {cid}" if is_new else top_label
            cluster_label_map[cid] = label

            cluster_text = " ".join(combined[i] for i in indices)
            keywords = self.embedder.extract_keywords(cluster_text, top_k=8)
            summaries.append(
                ClusterSummary(
                    cluster_index=cid,
                    label=label,
                    document_indices=indices,
                    document_count=len(indices),
                    top_keywords=keywords,
                    avg_similarity=round(float(top_val), 4),
                    centroid=[round(float(x), 5) for x in centroid[:128]],
                    is_new_category=is_new,
                    category_scores=scores_dict,
                )
            )

        # Build per-document categorization results.
        results: list[CategorizationResult] = []
        for idx, (text, cid) in enumerate(zip(combined, cluster_out.labels)):
            cat_scores = {
                name: round(float(score), 4)
                for name, score in sorted(
                    zip(self._cat_names, cat_sims[idx]), key=lambda x: x[1], reverse=True
                )
            }
            type_scores = {
                name: round(float(score), 4)
                for name, score in sorted(
                    zip(self._type_names, type_sims[idx]), key=lambda x: x[1], reverse=True
                )
            }
            ranked = list(cat_scores.items())
            top_cat, top_score = ranked[0]
            second_score = ranked[1][1] if len(ranked) > 1 else 0.0
            is_outlier = cid < 0

            # If document belongs to a clear cluster, use cluster consensus when stronger.
            if cid >= 0 and not cluster_label_map[cid].startswith("Emerging Cluster"):
                cluster_cat = cluster_label_map[cid]
                if cat_scores.get(cluster_cat, 0.0) >= UNKNOWN_SIMILARITY_THRESHOLD:
                    top_cat = cluster_cat
                    top_score = max(top_score, cat_scores[cluster_cat])

            confidence, conf_level, review_required = _calibrate_confidence(
                top_score, second_score, is_outlier
            )

            if conf_level == "uncertain":
                assigned = UNKNOWN_CATEGORY
                explanation = (
                    "Document does not match any known insurance category with sufficient "
                    "confidence. Flagged for review."
                )
            elif is_outlier and review_required:
                assigned = top_cat
                explanation = (
                    f"Outlier document (no cluster); tentatively matched '{top_cat}' "
                    f"({confidence:.0%}). Review recommended."
                )
            else:
                assigned = top_cat
                explanation = (
                    f"Assigned to '{top_cat}' (cluster {cid if cid >= 0 else 'singleton'}, "
                    f"confidence {confidence:.0%}, level: {conf_level})."
                )

            best_type = next(iter(type_scores.keys()))
            keywords = self.embedder.extract_keywords(text, top_k=8)

            results.append(
                CategorizationResult(
                    insurance_category=assigned,
                    document_type=best_type,
                    confidence=confidence,
                    confidence_level=conf_level,
                    is_outlier=is_outlier,
                    review_required=review_required,
                    top_keywords=keywords,
                    category_scores=cat_scores,
                    type_scores=type_scores,
                    embedding=[round(float(x), 5) for x in doc_vecs[idx][:128]],
                    embedding_backend=self.embedder.backend,
                    cluster_method=cluster_out.method,
                    cluster_index=cid,
                    explanation=explanation,
                )
            )

        return results, summaries, cluster_out


def categorize_document_text(text: str, filename: str = "") -> CategorizationResult:
    """Convenience helper for single-document categorization."""
    engine = UnsupervisedCategorizer()
    return engine.categorize_single(text, filename=filename)
