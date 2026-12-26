"""Step 7 tests: Pros/Cons/Questions presentation + feedback (fictional only)."""

import asyncio

import fitz
import pytest

from app.services.presentation import build_presentation, prioritize
from tests.conftest import register_user


def _pdf(pages_lines):
    doc = fitz.open()
    for lines in pages_lines:
        page = doc.new_page()
        y = 72
        for line in lines:
            page.insert_text((56, y), line, fontsize=11)
            y += 22
    return doc.tobytes()


def rich_policy() -> bytes:
    return _pdf([
        [
            "Insurance Company: SampleCare Insurance Ltd",
            "Policy Name: Sample Health Secure Plan",
            "Sum Insured: Rs.5,00,000",
            "Premium Amount: Rs.12,500",
            "1. The policy covers hospitalization expenses incurred during an illness.",
            "2. The initial waiting period is 30 days for all illnesses.",
            "3. Pre-existing diseases are covered after a waiting period of 24 months.",
            "4. The insured shall pay a co-payment of 20% on every claim.",
        ],
        [
            "5. A deductible of Rs.5,000 shall apply on each claim.",
            "6. Room rent is limited to Rs.3,000 per day of hospitalization.",
            "7. Expenses for cosmetic surgery are excluded under this policy.",
        ],
    ])


def conflict_policy() -> bytes:
    return _pdf([
        [
            "Insurance Company: SampleCare Insurance Ltd",
            "1. The initial waiting period is 30 days for all illnesses.",
            "2. The policy provides coverage for cataract treatment expenses incurred during hospitalization.",
        ],
        [
            "3. No claim shall be admissible during the first 60 days of this policy.",
            "4. Expenses for cataract are excluded under this policy.",
        ],
    ])


def thin_policy() -> bytes:
    return _pdf([[
        "Insurance Company: SampleCare Insurance Ltd",
        "1. This document describes the general terms of the plan.",
    ]])


async def _upload_run(client, headers, data):
    resp = await client.post(
        "/api/v1/documents/upload", headers=headers,
        files={"file": ("p.pdf", data, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    document_id = resp.json()["document_id"]
    resp = await client.post(f"/api/v1/documents/{document_id}/analyse", headers=headers)
    assert resp.status_code == 202, resp.text
    analysis_id = None
    for _ in range(60):
        await asyncio.sleep(0.5)
        body = (await client.get(f"/api/v1/documents/{document_id}/status", headers=headers)).json()
        analysis_id = body.get("analysis_id") or analysis_id
        if body["document_status"] in ("completed", "review_required", "failed"):
            break
    for _ in range(40):
        hs = (await client.get(f"/api/v1/analyses/{analysis_id}/status", headers=headers)).json()
        if hs["hybrid_status"] == "completed":
            break
        await asyncio.sleep(0.5)
    return document_id, analysis_id


def test_prioritize_matrix():
    assert prioritize("exclusion", "verified", "cataract")[0] == "high"
    assert prioritize("waiting_period", "conflicting", "30 days")[0] == "high"
    assert prioritize("room_rent_limit", "verified", "Rs.3,000")[0] == "medium"
    assert prioritize("coverage", "verified", None)[0] == "low"
    # ML confidence never enters: same category/value, different confidence
    # inputs are not even parameters of this function.
    p, reasons = prioritize("deductible", "verified", "Rs.5,000")
    assert p == "high" and reasons


@pytest.mark.asyncio
async def test_pros_cons_questions_rich_policy(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id, analysis_id = await _upload_run(client, headers, rich_policy())

    pros = (await client.get(f"/api/v1/analyses/{analysis_id}/pros?page_size=100", headers=headers)).json()
    cons = (await client.get(f"/api/v1/analyses/{analysis_id}/cons?page_size=100", headers=headers)).json()
    questions = (await client.get(f"/api/v1/analyses/{analysis_id}/questions?page_size=100", headers=headers)).json()

    # Pros: only coverage benefits, evidence-backed, never unsupported
    assert pros["total"] >= 1
    for p in pros["items"]:
        assert p["kind"] == "pro"
        assert p["extra"]["validation_status"] in ("verified", "partially_supported", "requires_review", "conflicting")
        assert p["page_number"] in (1, 2)
        assert p["supporting_excerpt"]
        assert p["importance"]  # why-it-matters present

    # Cons: every expected restriction value appears in an explanation
    con_text = " ".join(c["explanation"] for c in cons["items"])
    for expected in ("30 days", "24 months", "20%", "Rs.5,000", "Rs.3,000"):
        assert expected in con_text, expected
    con_categories = {c["category"] for c in cons["items"]}
    assert {"waiting_period", "co_payment", "deductible", "room_rent_limit", "exclusion"} <= con_categories
    # Missing information is never a con
    assert "missing_information" not in con_categories
    for c in cons["items"]:
        assert c["extra"]["priority"] in ("high", "medium", "low")
        assert c["extra"]["validation_status"] != "unsupported"

    # Questions: linked to real findings, prioritized, no duplicates
    q_items = questions["items"]
    assert q_items
    seen_texts = set()
    for q in q_items:
        assert q["kind"] == "question"
        assert q["extra"]["related_finding_id"]
        assert q["extra"]["priority"] in ("high", "medium", "low")
        assert q["importance"]  # why it matters
        assert q["title"] not in seen_texts
        seen_texts.add(q["title"])
    q_text = " ".join(q["title"] for q in q_items)
    assert "co-payment" in q_text  # scope question for the 20% co-payment

    # Existing analysis endpoint (Step 3 build_result) now carries content
    result = (await client.get(f"/api/v1/documents/{document_id}/analysis", headers=headers)).json()
    assert result["pros"] and result["cons"] and result["questions"]
    assert result["overview"]["insurer"] == "SampleCare Insurance Ltd"
    assert result["overview"]["sum_insured"] == "Rs.5,00,000"

    # Overview endpoint matches
    overview = (await client.get(f"/api/v1/analyses/{analysis_id}/overview", headers=headers)).json()
    assert overview["insurer"] == "SampleCare Insurance Ltd"
    assert overview["premium"] == "Rs.12,500"


@pytest.mark.asyncio
async def test_finding_detail_and_evidence(client):
    user = await register_user(client)
    headers = user["headers"]
    _, analysis_id = await _upload_run(client, headers, rich_policy())
    cons = (await client.get(f"/api/v1/analyses/{analysis_id}/cons?page_size=100", headers=headers)).json()["items"]
    target = next(c for c in cons if c["category"] == "deductible")

    detail = await client.get(f"/api/v1/analyses/{analysis_id}/findings/{target['id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == target["id"]

    ev = await client.get(f"/api/v1/analyses/{analysis_id}/findings/{target['id']}/evidence", headers=headers)
    assert ev.status_code == 200, ev.text
    body = ev.json()
    assert body["page_number"] == target["page_number"]
    assert body["supporting_excerpt"] in (body["original_clause_text"] or "")
    assert body["evidence"]  # at least the primary reference

    missing = await client.get(f"/api/v1/analyses/{analysis_id}/findings/nope/evidence", headers=headers)
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_questions_for_missing_and_conflicts(client):
    user = await register_user(client)
    headers = user["headers"]

    # Thin policy: no cons, questions about missing basics
    _, thin_id = await _upload_run(client, headers, thin_policy())
    cons = (await client.get(f"/api/v1/analyses/{thin_id}/cons", headers=headers)).json()
    assert cons["total"] == 0
    qs = (await client.get(f"/api/v1/analyses/{thin_id}/questions?page_size=100", headers=headers)).json()["items"]
    q_text = " ".join(q["title"].lower() for q in qs)
    assert "sum insured" in q_text and "waiting period" in q_text

    # Conflict policy: conflicting cons + high-priority conflict question
    _, conf_id = await _upload_run(client, headers, conflict_policy())
    cons = (await client.get(f"/api/v1/analyses/{conf_id}/cons?page_size=100", headers=headers)).json()["items"]
    assert any(c["extra"]["validation_status"] == "conflicting" for c in cons)
    qs = (await client.get(f"/api/v1/analyses/{conf_id}/questions?page_size=100", headers=headers)).json()["items"]
    assert any(q["extra"]["priority"] == "high" and "conflict" in q["title"].lower() for q in qs)


@pytest.mark.asyncio
async def test_unsupported_excluded_from_presentation(client):
    """An unsupported InsuranceFinding must never become a Pro/Con."""
    from sqlalchemy import select

    from app.database.models.analysis import Analysis
    from app.database.models.document import Document
    from app.database.models.finding import AnalysisFinding
    from app.database.models.insurance_finding import InsuranceFinding
    from app.database.session import async_session

    user = await register_user(client)
    headers = user["headers"]
    document_id, analysis_id = await _upload_run(client, headers, thin_policy())

    async with async_session() as db:
        db.add(InsuranceFinding(
            document_id=document_id, analysis_id=analysis_id,
            category="coverage", title="Invented benefit",
            summary="This benefit is not in the policy.",
            detailed_explanation="Fabricated.", explanation_method="template",
            extracted_value=None, original_clause_text=None, supporting_excerpt=None,
            evidence_json="[]", page_number=None, clause_id=None,
            rule_id="COVERAGE_001", ml_prediction_json="{}", model_version="1.0.0",
            evidence_status="explicitly_stated", validation_status="unsupported",
            confidence_metadata_json="{}", requires_review=True,
        ))
        await db.commit()
        document = await db.get(Document, document_id)
        analysis = await db.get(Analysis, analysis_id)
        counts = await build_presentation(db, document=document, analysis=analysis)
        await db.commit()
        assert counts["excluded_unsupported"] >= 1
        bad = await db.scalars(
            select(AnalysisFinding).where(
                AnalysisFinding.analysis_id == analysis_id,
                AnalysisFinding.title == "Invented benefit",
            )
        )
        assert bad.first() is None


@pytest.mark.asyncio
async def test_feedback_flow_and_ownership(client):
    owner = await register_user(client)
    headers = owner["headers"]
    _, analysis_id = await _upload_run(client, headers, rich_policy())
    pros = (await client.get(f"/api/v1/analyses/{analysis_id}/pros", headers=headers)).json()["items"]
    finding_id = pros[0]["id"]

    resp = await client.post(
        f"/api/v1/analyses/{analysis_id}/findings/{finding_id}/feedback",
        headers=headers,
        json={"feedback_type": "helpful", "comment": "Clear explanation."},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["feedback_type"] == "helpful"

    bad = await client.post(
        f"/api/v1/analyses/{analysis_id}/findings/{finding_id}/feedback",
        headers=headers, json={"feedback_type": "nonsense"},
    )
    assert bad.status_code == 422

    listed = await client.get(
        f"/api/v1/analyses/{analysis_id}/findings/{finding_id}/feedback", headers=headers
    )
    assert listed.status_code == 200 and len(listed.json()) == 1

    intruder = await register_user(client)
    for method, path in (
        ("get", f"/api/v1/analyses/{analysis_id}/pros"),
        ("get", f"/api/v1/analyses/{analysis_id}/cons"),
        ("get", f"/api/v1/analyses/{analysis_id}/questions"),
        ("get", f"/api/v1/analyses/{analysis_id}/overview"),
        ("get", f"/api/v1/analyses/{analysis_id}/findings/{finding_id}"),
        ("post", f"/api/v1/analyses/{analysis_id}/findings/{finding_id}/feedback"),
    ):
        resp = await client.request(method, path, headers=intruder["headers"],
                                     json={"feedback_type": "helpful"} if method == "post" else None)
        assert resp.status_code == 404, (method, path, resp.text)
