"""Dimensionality reduction (UMAP / TruncatedSVD) and HDBSCAN clustering.

Automatically discovers document clusters without specifying the number of
categories beforehand. Uses `umap-learn` and `hdbscan` when installed; falls
back cleanly to `sklearn.decomposition.TruncatedSVD` and `sklearn.cluster.HDBSCAN`
so the entire pipeline runs reliably on Python 3.14 without C++ build tools.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger("policylens.unsupervised.clusterer")


@dataclass
class ClusterOutput:
    labels: list[int]  # -1 means noise / outlier
    probabilities: list[float]
    method: str
    reduction_method: str
    n_clusters: int


def reduce_dimensions(
    embeddings: np.ndarray,
    n_components: int = 8,
    random_state: int = 42,
) -> tuple[np.ndarray, str]:
    """Reduce embedding dimensions using UMAP (preferred) or TruncatedSVD."""
    n_samples, n_features = embeddings.shape
    if n_samples < 4 or n_features <= 2:
        return embeddings, "none"

    target_dim = max(2, min(n_components, n_samples - 2, n_features - 1))

    try:
        import umap  # type: ignore

        n_neighbors = max(2, min(15, n_samples - 1))
        reducer = umap.UMAP(
            n_components=target_dim,
            n_neighbors=n_neighbors,
            min_dist=0.1,
            metric="cosine",
            random_state=random_state,
        )
        reduced = reducer.fit_transform(embeddings)
        return np.asarray(reduced, dtype=np.float32), "umap"
    except Exception:  # noqa: BLE001 - fall back to TruncatedSVD
        from sklearn.decomposition import TruncatedSVD

        svd = TruncatedSVD(n_components=target_dim, random_state=random_state)
        reduced = svd.fit_transform(embeddings)
        return np.asarray(reduced, dtype=np.float32), "truncated_svd"


def cluster_embeddings(
    embeddings: np.ndarray,
    min_cluster_size: int = 2,
    min_samples: int = 1,
) -> ClusterOutput:
    """Cluster document embeddings with HDBSCAN (no preset k required)."""
    n_samples = embeddings.shape[0]
    if n_samples < min_cluster_size:
        # Not enough documents yet to form a density cluster.
        return ClusterOutput(
            labels=[-1] * n_samples,
            probabilities=[0.0] * n_samples,
            method="hdbscan_insufficient_samples",
            reduction_method="none",
            n_clusters=0,
        )

    reduced, red_method = reduce_dimensions(embeddings)

    try:
        import hdbscan as hdbscan_pkg  # type: ignore

        clusterer = hdbscan_pkg.HDBSCAN(
            min_cluster_size=min_cluster_size,
            min_samples=min_samples,
            metric="euclidean",
            prediction_data=False,
        )
        raw_labels = clusterer.fit_predict(reduced)
        raw_probs = getattr(clusterer, "probabilities_", np.ones(n_samples))
        method_name = f"hdbscan+{red_method}"
    except Exception:  # noqa: BLE001 - fall back to sklearn HDBSCAN
        from sklearn.cluster import HDBSCAN

        clusterer = HDBSCAN(
            min_cluster_size=min_cluster_size,
            min_samples=min_samples,
            metric="euclidean",
        )
        raw_labels = clusterer.fit_predict(reduced)
        raw_probs = getattr(clusterer, "probabilities_", np.ones(n_samples))
        method_name = f"sklearn_hdbscan+{red_method}"

    labels = [int(lbl) for lbl in raw_labels]
    probs = [float(p) if not np.isnan(p) else 0.0 for p in raw_probs]
    unique_clusters = {lbl for lbl in labels if lbl >= 0}
    return ClusterOutput(
        labels=labels,
        probabilities=probs,
        method=method_name,
        reduction_method=red_method,
        n_clusters=len(unique_clusters),
    )
