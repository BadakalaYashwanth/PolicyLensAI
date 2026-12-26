"""Step 5 tests: ML dataset/inference units + API end-to-end (fictional only)."""

import asyncio
import json

import fitz
import pytest

from ml.inference.entities import extract_entities_from_text
from ml.inference.service import (
    classify_clauses,
    detect_restrictions,
    get_model_metadata,
    run_ml_analysis_for_texts,
)
from tests.conftest import register_user


def make_ml_policy() -> bytes:
    lines = [
        "Fictional Health Plan",
        "1. Waiting Period: A waiting period of 30 days applies after inception.",
        "2. Deductible: The insured shall bear a deductible of Rs.5,000 for each claim.",
        "3. Exclusion: Expenses for cosmetic surgery are excluded under this policy.",
        "4. Co-payment: The insured shall pay a co-payment of 20% of each claim.",
    ]
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((56, y), line, fontsize=11)
        y += 22
    return doc.tobytes()


# --- entity extraction units --------------------------------------------------

def test_entities_have_exact_spans():
    text = "A waiting period of 30 days applies; deductible Rs.5,000 and co-payment of 20%."
    for e in extract_entities_from_text(text):
        assert text[e["start"]:e["end"]] == e["value"]


def test_money_span_excludes_trailing_comma():
    text = "The limit is Rs.2,500, subject to terms."
    ents = extract_entities_from_text(text)
    money = [e for e in ents if e["value"].startswith("Rs.")]
    assert money and money[0]["value"] == "Rs.2,500"


def test_age_span_is_number_and_unit_only():
    ents = extract_entities_from_text("After the age of 65 years, cover continues.")
    ages = [e for e in ents if e["type"] == "AGE"]
    assert ages and ages[0]["value"] == "65 years"


def test_disease_multiword_and_waiting_period():
    ents = extract_entities_from_text(
        "Claims for gall bladder stones are not payable during the first 60 days."
    )
    types = {(e["type"], e["value"]) for e in ents}
    assert ("DISEASE", "gall bladder stones") in types
    assert ("WAITING_PERIOD", "60 days") in types


def test_percentage_and_date():
    ents = extract_entities_from_text("Co-payment of 15% applies from 15/08/2026.")
    types = {(e["type"], e["value"]) for e in ents}
    assert ("PERCENTAGE", "15%") in types
    assert ("DATE", "15/08/2026") in types


def test_empty_text_yields_no_entities():
    assert extract_entities_from_text("") == []
    assert extract_entities_from_text("   ") == []


# --- inference service --------------------------------------------------------

def test_metadata_matches_artifact():
    meta = get_model_metadata()
    assert meta["model_available"] is True
    assert meta["model_version"] == "1.0.0"
    assert meta["review_threshold"] == 0.3
    assert "exclusion" in meta["labels"] and "waiting_period" in meta["labels"]


def test_classify_deductible_template():
    [result] = classify_clauses(
        ["The insured shall bear a deductible of Rs.5,000 for each claim."]
    )
    labels = {p["label"] for p in result["labels"]}
    assert "deductible" in labels
    assert result["model_available"] is True
    assert result["model_version"] == "1.0.0"


def test_restrictions_identified_not_scored():
    results = run_ml_analysis_for_texts(
        [
            "The insured shall bear a deductible of Rs.5,000 for each claim.",
            "This policy covers hospitalization expenses during the insured event.",
        ]
    )
    restrictions = detect_restrictions(
        [r["prediction"] for r in results], [r["entities"] for r in results]
    )
    assert restrictions[0]["is_restriction"] is True
    assert "deductible" in restrictions[0]["matched_labels"]
    # No severity/quality score anywhere in the restriction payload.
    assert set(restrictions[0]) == {
        "is_restriction", "matched_labels", "matched_entities", "critical_labels"
    }
    assert restrictions[1]["is_restriction"] is False


def test_dataset_files_are_valid_and_leakage_free():
    from pathlib import Path

    base = Path(__file__).resolve().parents[1] / "ml" / "datasets"
    stats = json.loads((base / "statistics.json").read_text(encoding="utf-8"))
    assert stats["duplicate_texts"] == 0
    assert stats["valid"] is True
    seen_docs: dict[str, str] = {}
    for split in ("train", "validation", "test"):
        for line in (base / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            owner = seen_docs.setdefault(record["source_reference"], split)
            assert owner == split, f"leakage: {record['source_reference']} in {owner} and {split}"
            for e in record["entities"]:
                assert record["text"][e["start"]:e["end"]] == e["value"]


# --- API end-to-end ------------------------------------------------------------

async def _upload_and_analyse(client, headers):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("ml-policy.pdf", make_ml_policy(), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    document_id = resp.json()["document_id"]
    resp = await client.post(f"/api/v1/documents/{document_id}/analyse", headers=headers)
    assert resp.status_code == 202, resp.text
    for _ in range(60):
        status = await client.get(f"/api/v1/documents/{document_id}/status", headers=headers)
        assert status.status_code == 200, status.text
        if status.json()["document_status"] in ("completed", "review_required", "failed"):
            break
        await asyncio.sleep(0.5)
    return document_id


@pytest.mark.asyncio
async def test_ml_api_end_to_end(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_and_analyse(client, headers)

    # Models endpoint (public-safe metadata, no internal paths)
    resp = await client.get("/api/v1/models", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["model_version"] == "1.0.0"
    assert "artifact" not in body and "path" not in json.dumps(body).lower()

    # ML results after automatic post-extraction run
    for _ in range(20):
        resp = await client.get(f"/api/v1/documents/{document_id}/ml-results", headers=headers)
        assert resp.status_code == 200, resp.text
        if resp.json()["ml_status"] == "completed":
            break
        await asyncio.sleep(0.5)
    body = resp.json()
    assert body["ml_status"] == "completed"
    assert "not verified facts" in body["disclaimer"]
    assert body["total_clauses"] >= 1
    # Original text always present and unchanged by predictions
    for clause in body["clauses"]:
        assert clause["original_text"].strip()
    all_labels = {p["label"] for c in body["clauses"] for p in c["predicted_labels"]}
    assert all_labels & {"deductible", "waiting_period", "exclusion", "co_payment"}

    # Clause predictions + entities endpoints
    resp = await client.get(
        f"/api/v1/documents/{document_id}/clause-predictions", headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] >= 1
    assert resp.json()["model_version"] == "1.0.0"

    resp = await client.get(
        f"/api/v1/documents/{document_id}/extracted-entities", headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] >= 1

    # Re-run ML analysis explicitly
    resp = await client.post(
        f"/api/v1/documents/{document_id}/run-ml-analysis", headers=headers
    )
    assert resp.status_code == 202, resp.text
    for _ in range(20):
        resp = await client.get(f"/api/v1/documents/{document_id}/ml-results", headers=headers)
        if resp.json()["ml_status"] == "completed":
            break
        await asyncio.sleep(0.5)
    assert resp.json()["ml_status"] == "completed"


@pytest.mark.asyncio
async def test_ml_results_ownership_isolation(client):
    owner = await register_user(client)
    document_id = await _upload_and_analyse(client, owner["headers"])

    intruder = await register_user(client)
    for path in (
        f"/api/v1/documents/{document_id}/ml-results",
        f"/api/v1/documents/{document_id}/clause-predictions",
        f"/api/v1/documents/{document_id}/extracted-entities",
    ):
        resp = await client.get(path, headers=intruder["headers"])
        assert resp.status_code == 404, (path, resp.text)
    resp = await client.post(
        f"/api/v1/documents/{document_id}/run-ml-analysis", headers=intruder["headers"]
    )
    assert resp.status_code == 404, resp.text
