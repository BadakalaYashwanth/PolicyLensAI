"""Step 10 tests: PDF report generation (§9).

Covers content (all sections, evidence, page refs, missing-info labels,
disclaimer), rendering (multi-page, long clauses, special characters,
empty findings, page numbers), versioning, and security (cross-user
404s, unauthenticated 401, owner-only delete/download).
"""

import asyncio
import re
from datetime import datetime, timezone

import fitz  # PyMuPDF — verifies rendered output textually
import pytest

from app.services.reporting.data import EvidenceView, FindingView, ReportData
from app.services.reporting.pdf import render_report
from tests.conftest import register_user
from tests.test_step8 import _upload_run, rich_policy
from tests.test_step9 import _upload_only


async def _poll_report(client, headers, report_id, timeout=90):
    deadline = asyncio.get_event_loop().time() + timeout
    last = None
    while asyncio.get_event_loop().time() < deadline:
        resp = await client.get(f"/api/v1/reports/{report_id}", headers=headers)
        assert resp.status_code == 200, resp.text
        last = resp.json()
        if last["status"] in ("ready", "failed"):
            return last
        await asyncio.sleep(0.5)
    raise AssertionError(f"report did not finish: {last}")


def _pdf_text(pdf_bytes: bytes) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    raw = "".join(page.get_text() for page in doc)
    return re.sub(r"\s+", " ", raw)


@pytest.mark.asyncio
async def test_full_report_lifecycle_and_content(client):
    """Generate -> pending -> ready -> download; all 11 sections present."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, analysis_id = await _upload_run(client, headers, rich_policy())

    resp = await client.post(
        "/api/v1/reports/generate", headers=headers,
        json={"document_id": document_id, "report_type": "full", "format": "pdf", "language": "en"},
    )
    assert resp.status_code == 202, resp.text
    report = resp.json()
    assert report["status"] == "pending" and report["version"] == 1
    assert report["download_available"] is False

    done = await _poll_report(client, headers, report["id"])
    assert done["status"] == "ready", done
    assert done["download_available"] is True
    assert done["file_size_bytes"] and done["file_size_bytes"] > 1000

    dl = await client.get(f"/api/v1/reports/{report['id']}/download", headers=headers)
    assert dl.status_code == 200, dl.text
    assert "pdf" in dl.headers["content-type"]
    text = _pdf_text(dl.content)
    for section in (
        "Insurance Policy Analysis Report",
        "Executive Summary",
        "Policy Overview",
        "Pros",
        "Cons and Restrictions",
        "Waiting Periods",
        "Exclusions",
        "Important Policy Conditions",
        "Questions to Ask",
        "Supporting Evidence",
        "Limitations and Disclaimer",
    ):
        assert section in text, section
    # Evidence carries original page references.
    assert re.search(r"Page [12]\b", text), text[:2000]
    # Disclaimer wording.
    assert "not" in text and "legally binding insurance advice" in text
    # Page numbering footer.
    assert re.search(r"Page \d+ of \d+", text)
    # Overview facts come from the saved analysis (rich fixture values).
    assert "SampleCare" in text


@pytest.mark.asyncio
async def test_executive_report_is_shorter(client):
    """Executive type keeps summary/overview/pros/cons/questions, drops
    the evidence appendix and dedicated long sections."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())

    resp = await client.post(
        "/api/v1/reports/generate", headers=headers,
        json={"document_id": document_id, "report_type": "executive"},
    )
    assert resp.status_code == 202, resp.text
    done = await _poll_report(client, headers, resp.json()["id"])
    assert done["status"] == "ready"

    dl = await client.get(f"/api/v1/reports/{done['id']}/download", headers=headers)
    text = _pdf_text(dl.content)
    assert "Executive Summary" in text
    assert "Questions to Ask" in text
    assert "Supporting Evidence" not in text


@pytest.mark.asyncio
async def test_versioning_never_overwrites(client):
    """Regeneration creates v2; v1 remains listed and downloadable."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())

    ids = []
    for _ in range(2):
        resp = await client.post(
            "/api/v1/reports/generate", headers=headers,
            json={"document_id": document_id, "report_type": "full"},
        )
        assert resp.status_code == 202, resp.text
        done = await _poll_report(client, headers, resp.json()["id"])
        assert done["status"] == "ready"
        ids.append(done["id"])

    listing = await client.get(
        f"/api/v1/reports?document_id={document_id}", headers=headers
    )
    assert listing.status_code == 200
    versions = sorted(r["version"] for r in listing.json())
    assert versions == [1, 2]
    for rid in ids:
        dl = await client.get(f"/api/v1/reports/{rid}/download", headers=headers)
        assert dl.status_code == 200 and dl.content[:5] == b"%PDF-"


@pytest.mark.asyncio
async def test_security_cross_user_and_unauthenticated(client):
    """Other users get 404 everywhere; anonymous gets 401."""
    owner = await register_user(client)
    other = await register_user(client)
    document_id, _ = await _upload_run(client, owner["headers"], rich_policy())

    resp = await client.post(
        "/api/v1/reports/generate", headers=owner["headers"],
        json={"document_id": document_id, "report_type": "full"},
    )
    ready = await _poll_report(client, owner["headers"], resp.json()["id"])
    rid = ready["id"]

    assert (await client.get(f"/api/v1/reports/{rid}", headers=other["headers"])).status_code == 404
    assert (await client.get(f"/api/v1/reports/{rid}/download", headers=other["headers"])).status_code == 404
    assert (await client.delete(f"/api/v1/reports/{rid}", headers=other["headers"])).status_code == 404
    blocked = await client.post(
        "/api/v1/reports/generate", headers=other["headers"],
        json={"document_id": document_id, "report_type": "full"},
    )
    assert blocked.status_code == 404

    assert (await client.get(f"/api/v1/reports/{rid}")).status_code == 401
    assert (await client.get("/api/v1/reports")).status_code == 401

    # Owner can still access after others' attempts.
    assert (await client.get(f"/api/v1/reports/{rid}", headers=owner["headers"])).status_code == 200


@pytest.mark.asyncio
async def test_delete_removes_report_and_file(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())
    resp = await client.post(
        "/api/v1/reports/generate", headers=headers,
        json={"document_id": document_id, "report_type": "full"},
    )
    ready = await _poll_report(client, headers, resp.json()["id"])

    resp = await client.delete(f"/api/v1/reports/{ready['id']}", headers=headers)
    assert resp.status_code == 204
    assert (await client.get(f"/api/v1/reports/{ready['id']}", headers=headers)).status_code == 404
    listing = await client.get("/api/v1/reports", headers=headers)
    assert all(r["id"] != ready["id"] for r in listing.json())


@pytest.mark.asyncio
async def test_generation_blocked_until_analysis_completes(client):
    """No analysis yet -> 409, never a fabricated report."""
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())
    resp = await client.post(
        "/api/v1/reports/generate", headers=headers,
        json={"document_id": document_id, "report_type": "full"},
    )
    assert resp.status_code == 409, resp.text


@pytest.mark.asyncio
async def test_legacy_document_report_endpoints(client):
    """Step 3 surface delegates: GET 404 before generation, POST works."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())

    assert (await client.get(f"/api/v1/documents/{document_id}/report", headers=headers)).status_code == 404
    resp = await client.post(f"/api/v1/documents/{document_id}/report/generate", headers=headers, json={})
    assert resp.status_code == 200, resp.text
    await _poll_report(client, headers, resp.json()["id"])
    latest = await client.get(f"/api/v1/documents/{document_id}/report", headers=headers)
    assert latest.status_code == 200 and latest.json()["status"] == "ready"


def test_renderer_long_clauses_special_chars_and_empty_fields():
    """Unit render: long clause wraps across pages, ₹ renders, missing
    optional fields show the not-found label, page totals stamped."""
    long_clause = (
        "The Company shall pay the hospitalisation expenses incurred by the Insured Person "
        "up to the Sum Insured of ₹5,00,000 per Policy Year, subject to the terms and conditions "
        "including a co-payment of 20% on every claim and a room rent limit of ₹4,000 per day. " * 12
    )
    data = ReportData(
        report_id="unit-report", report_type="full", version=3,
        document_id="doc", document_name="unit.pdf", analysis_id="an",
        generated_at=datetime.now(timezone.utc),
        overview={},  # everything missing
        pros=[FindingView(
            title="Hospitalisation cover up to ₹5,00,000",
            explanation="Covers in-patient hospitalisation expenses.",
            importance="Core benefit of the policy.",
            related_condition="Subject to co-payment",
            excerpt=long_clause, page_number=3, clause_reference="Clause 2.1",
            section_name="Benefits", category="benefit", priority="high",
            validation_status="verified",
        )],
        cons=[], questions=[], waiting_periods=[], exclusions=[], conditions=[],
        evidence=[EvidenceView(excerpt=long_clause, page_number=3, clause_reference="2.1",
                                section_name="Benefits", validation_status="verified")],
        conflicts_open=0,
    )
    pdf = render_report(data)
    doc = fitz.open(stream=pdf, filetype="pdf")
    assert doc.page_count >= 3  # cover + long content spans pages
    text = re.sub(r"\s+", " ", "".join(p.get_text() for p in doc))
    assert "₹5,00,000" in text
    assert "Not found in uploaded document" in text
    assert re.search(r"Page \d+ of \d+", text)
    # No clipping: the long clause's tail must survive rendering.
    assert "room rent limit of ₹4,000 per day" in text
