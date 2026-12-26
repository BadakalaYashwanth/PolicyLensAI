"""Dataset validation + statistics (Step 5 §6).

Checks: duplicates, empty text, invalid labels, entity span integrity,
page numbers, source-document leakage across splits, label distribution.
Writes ml/datasets/statistics.json and prints a summary.

Usage: python -m ml.scripts.validate_dataset
"""

import json
from collections import Counter
from pathlib import Path

from ml.evaluation.metrics import LABELS

DATASETS_DIR = Path(__file__).resolve().parents[1] / "datasets"
SPLITS = ("train", "validation", "test")


def load_split(name: str) -> list[dict]:
    path = DATASETS_DIR / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate() -> dict:
    errors: list[str] = []
    splits = {name: load_split(name) for name in SPLITS}
    seen_texts: dict[str, str] = {}
    sources_by_split: dict[str, set[str]] = {}
    label_counts: Counter = Counter()
    entity_counts: Counter = Counter()
    split_sizes = {}

    for split_name, records in splits.items():
        split_sizes[split_name] = len(records)
        sources_by_split[split_name] = set()
        for r in records:
            rid = r.get("record_id", "?")
            text = (r.get("text") or "").strip()
            if not text:
                errors.append(f"{split_name}/{rid}: empty text")
            if text in seen_texts:
                errors.append(f"{split_name}/{rid}: duplicate clause text (first in {seen_texts[text]})")
            seen_texts[text] = f"{split_name}/{rid}"
            if not r.get("labels"):
                errors.append(f"{split_name}/{rid}: missing labels")
            for label in r.get("labels", []):
                if label not in LABELS:
                    errors.append(f"{split_name}/{rid}: invalid label {label!r}")
                label_counts[label] += 1
            for ent in r.get("entities", []):
                entity_counts[ent.get("type", "?")] += 1
                s, e = ent.get("start"), ent.get("end")
                if not (isinstance(s, int) and isinstance(e, int) and 0 <= s < e <= len(text)):
                    errors.append(f"{split_name}/{rid}: invalid entity span {ent}")
                elif text[s:e] != ent.get("value"):
                    errors.append(f"{split_name}/{rid}: entity span mismatch {ent} vs {text[s:e]!r}")
            if not isinstance(r.get("page_number"), int) or r["page_number"] < 1:
                errors.append(f"{split_name}/{rid}: invalid page_number")
            if not r.get("source_reference"):
                errors.append(f"{split_name}/{rid}: missing source_reference")
            sources_by_split[split_name].add(r.get("source_reference"))

    # Source-document leakage across splits.
    names = list(sources_by_split)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            overlap = sources_by_split[names[i]] & sources_by_split[names[j]]
            if overlap:
                errors.append(f"LEAKAGE between {names[i]} and {names[j]}: {sorted(overlap)}")

    for label in LABELS:
        if label_counts[label] == 0:
            errors.append(f"label never used: {label}")

    stats = {
        "total_records": sum(split_sizes.values()),
        "split_sizes": split_sizes,
        "source_documents": sorted(set().union(*sources_by_split.values())),
        "source_documents_per_split": {k: sorted(v) for k, v in sources_by_split.items()},
        "records_per_label": dict(sorted(label_counts.items())),
        "entity_counts": dict(sorted(entity_counts.items())),
        "total_entities": sum(entity_counts.values()),
        "duplicate_texts": sum(1 for e in errors if "duplicate" in e),
        "validation_errors": errors,
        "valid": not errors,
    }
    out = DATASETS_DIR / "statistics.json"
    out.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


def main() -> None:
    stats = validate()
    print(f"Records: {stats['total_records']}  splits={stats['split_sizes']}")
    print(f"Source documents: {len(stats['source_documents'])} (doc-level split, leakage-checked)")
    print(f"Entities annotated: {stats['total_entities']}  duplicates: {stats['duplicate_texts']}")
    print("Labels:", stats["records_per_label"])
    if stats["validation_errors"]:
        print(f"\n{len(stats['validation_errors'])} VALIDATION ERRORS:")
        for e in stats["validation_errors"][:20]:
            print(" -", e)
        raise SystemExit(1)
    print("\nDataset VALID. Statistics -> ml/datasets/statistics.json")


if __name__ == "__main__":
    main()
