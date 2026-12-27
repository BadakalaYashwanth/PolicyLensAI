"""Unsupervised ML document recognition & categorization package for PolicyLens AI."""

from ml.unsupervised.categories import (
    DOCUMENT_TYPES,
    INSURANCE_CATEGORIES,
    UNKNOWN_CATEGORY,
)
from ml.unsupervised.engine import UnsupervisedCategorizer, categorize_document_text

__all__ = [
    "DOCUMENT_TYPES",
    "INSURANCE_CATEGORIES",
    "UNKNOWN_CATEGORY",
    "UnsupervisedCategorizer",
    "categorize_document_text",
]
