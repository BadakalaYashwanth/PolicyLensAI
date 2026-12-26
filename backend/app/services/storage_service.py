"""Private local storage service for uploaded PDFs.

Files live under a private root (outside any web-served directory) with
generated, unguessable storage keys. Original filenames are never used as
paths, and every resolved path is verified to stay inside the storage root
(path-traversal protection).
"""

import hashlib
import re
from pathlib import Path

from app.core.config import get_settings

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def storage_root() -> Path:
    root = Path(get_settings().storage_root)
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def safe_display_filename(filename: str) -> str:
    """Sanitised display name only (never used as a filesystem path)."""
    name = Path(filename).name  # strip any directory components
    name = _UNSAFE_CHARS.sub("_", name).strip("._") or "document.pdf"
    return name[:255]


def build_storage_key(document_id: str) -> str:
    return f"{document_id}.pdf"


def save_pdf(document_id: str, data: bytes) -> tuple[str, str]:
    """Write PDF bytes to private storage. Returns (storage_key, sha256_hex)."""
    key = build_storage_key(document_id)
    root = storage_root()
    target = (root / key).resolve()
    if root not in target.parents:  # traversal guard (defence in depth)
        raise ValueError("Unsafe storage path")
    target.write_bytes(data)
    return key, hashlib.sha256(data).hexdigest()


def resolve_stored_path(storage_key: str) -> Path:
    """Resolve a storage key to an absolute path inside the private root.

    Raises ValueError on any traversal attempt. Used by the Step 4 pipeline
    to read back uploaded PDFs without exposing filesystem locations.
    """
    root = storage_root()
    target = (root / Path(storage_key).name).resolve()
    if target.parent != root:
        raise ValueError("Unsafe storage path")
    return target


def report_storage_key(report_id: str) -> str:
    """Flat storage key for a generated report (Step 10).

    Flat by design: `resolve_stored_path` only accepts basename keys
    directly under the private storage root.
    """
    return f"report-{report_id}.pdf"


def save_report_pdf(report_id: str, data: bytes) -> tuple[str, str]:
    """Write generated report bytes to private storage (Step 10)."""
    key = report_storage_key(report_id)
    root = storage_root()
    target = (root / key).resolve()
    if root not in target.parents:  # traversal guard (defence in depth)
        raise ValueError("Unsafe storage path")
    target.write_bytes(data)
    return key, hashlib.sha256(data).hexdigest()


def delete_stored_file(storage_key: str) -> None:
    root = storage_root()
    target = (root / Path(storage_key).name).resolve()
    if target.parent == root and target.exists():
        target.unlink()
