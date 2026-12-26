"""API tests for Step 3 (upload validation, auth, ownership, workflow, APIs)."""

import asyncio
import os
import uuid

import pytest

from app.database.session import async_session
from app.database.models.document import Document
from sqlalchemy import select

from tests.conftest import pdf_bytes, register_user, unique_email, upload_pdf


# --- Health / auth ------------------------------------------------------------


async def test_health(client):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_register_login_me_and_duplicate_email(client):
    user = await register_user(client)
    resp = await client.get("/api/v1/auth/me", headers=user["headers"])
    assert resp.status_code == 200
    assert resp.json()["email"] == user["email"]

    dup = await client.post(
        "/api/v1/auth/register",
        json={"email": user["email"], "password": "another-password-1"},
    )
    assert dup.status_code == 409

    login = await client.post(
        "/api/v1/auth/login", json={"email": user["email"], "password": user["password"]}
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


async def test_login_wrong_password_and_no_auth(client):
    user = await register_user(client)
    bad = await client.post(
        "/api/v1/auth/login", json={"email": user["email"], "password": "wrong-password"}
    )
    assert bad.status_code == 401
    assert "incorrect" in bad.json()["detail"]  # generic message, no leakage

    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


# --- Upload validation ---------------------------------------------------------


async def test_upload_valid_pdf(client):
    user = await register_user(client)
    data = await upload_pdf(client, user["headers"], tag="valid1")
    assert data["status"] == "uploaded"
    assert data["document_id"]
    # Stored outside web roots with a generated key (no original filename path)
    async with async_session() as db:
        doc = await db.get(Document, data["document_id"])
        assert doc is not None
        assert doc.storage_key.endswith(".pdf")
        assert ".." not in doc.storage_key
        assert doc.file_hash and len(doc.file_hash) == 64
        stored = os.path.join("/tmp/pl_step3_storage", doc.storage_key)
        assert os.path.exists(stored)


async def test_upload_rejects_invalid_extension(client):
    user = await register_user(client)
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("notes.txt", pdf_bytes("x"), "application/pdf")},
    )
    assert resp.status_code == 422


async def test_upload_rejects_invalid_mime(client):
    user = await register_user(client)
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("policy.pdf", pdf_bytes("mime"), "image/png")},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_mime_type"


async def test_upload_rejects_invalid_signature(client):
    user = await register_user(client)
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("fake.pdf", b"this is not a pdf at all", "application/pdf")},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_pdf_signature"


async def test_upload_rejects_empty_file(client):
    user = await register_user(client)
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert resp.status_code == 422


async def test_upload_rejects_oversized_file(client):
    user = await register_user(client)
    big = b"%PDF-1.4\n" + b"x" * (11 * 1024 * 1024)
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("big.pdf", big, "application/pdf")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == "file_too_large"


async def test_upload_duplicate_rejected(client):
    user = await register_user(client)
    payload = pdf_bytes("duplicate-tag")
    r1 = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("policy.pdf", payload, "application/pdf")},
    )
    assert r1.status_code == 201
    r2 = await client.post(
        "/api/v1/documents/upload",
        headers=user["headers"],
        files={"file": ("policy-copy.pdf", payload, "application/pdf")},
    )
    assert r2.status_code == 409
    assert r2.json()["code"] == "duplicate_document"


async def test_upload_unsafe_filename_is_sanitised(client):
    user = await register_user(client)
    data = await upload_pdf(
        client, user["headers"], tag="traversal", filename="../../evil.pdf"
    )
    async with async_session() as db:
        doc = await db.get(Document, data["document_id"])
        assert doc.original_filename == "evil.pdf"
        assert "/" not in doc.storage_key and ".." not in doc.storage_key
        assert os.path.exists(os.path.join("/tmp/pl_step3_storage", doc.storage_key))
    assert not os.path.exists("/tmp/evil.pdf")


async def test_upload_requires_auth(client):
    resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("policy.pdf", pdf_bytes("noauth"), "application/pdf")},
    )
    assert resp.status_code == 401


# --- Document retrieval / ownership --------------------------------------------


async def test_document_retrieval_and_ownership_isolation(client):
    owner = await register_user(client)
    other = await register_user(client)
    data = await upload_pdf(client, owner["headers"], tag="owner1")

    ok = await client.get(f"/api/v1/documents/{data['document_id']}", headers=owner["headers"])
    assert ok.status_code == 200
    assert "storage_key" not in ok.json()  # internal path never exposed

    denied = await client.get(f"/api/v1/documents/{data['document_id']}", headers=other["headers"])
    assert denied.status_code == 404  # 404, not 403: existence is not leaked

    missing = await client.get(f"/api/v1/documents/{uuid.uuid4()}", headers=owner["headers"])
    assert missing.status_code == 404


async def test_document_history_pagination_filter_search(client):
    user = await register_user(client)
    for i in range(3):
        await upload_pdf(client, user["headers"], tag=f"hist{i}", filename=f"hist-{i}.pdf")

    page1 = await client.get("/api/v1/documents?page=1&page_size=2", headers=user["headers"])
    assert page1.status_code == 200
    body = page1.json()
    assert body["total"] == 3 and len(body["items"]) == 2 and body["page"] == 1

    page2 = await client.get("/api/v1/documents?page=2&page_size=2", headers=user["headers"])
    assert len(page2.json()["items"]) == 1

    filtered = await client.get("/api/v1/documents?status=uploaded", headers=user["headers"])
    assert filtered.json()["total"] == 3
    none_match = await client.get("/api/v1/documents?status=completed", headers=user["headers"])
    assert none_match.json()["total"] == 0

    searched = await client.get("/api/v1/documents?search=hist-1", headers=user["headers"])
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["original_filename"] == "hist-1.pdf"

    bad_status = await client.get("/api/v1/documents?status=bogus", headers=user["headers"])
    assert bad_status.status_code == 422


# --- Analysis workflow -----------------------------------------------------------


async def _poll_status(client, headers, document_id, want="completed", timeout=15):
    for _ in range(int(timeout * 2)):
        resp = await client.get(f"/api/v1/documents/{document_id}/status", headers=headers)
        assert resp.status_code == 200, resp.text
        if resp.json()["document_status"] == want:
            return resp.json()
        await asyncio.sleep(0.5)
    raise AssertionError(f"status did not reach {want}: {resp.json()}")


async def test_analyse_creates_job_and_completes_workflow(client):
    user = await register_user(client)
    uploaded = await upload_pdf(client, user["headers"], tag="workflow1")

    resp = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/analyse", headers=user["headers"]
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["job_id"] and body["analysis_id"] and body["status"] == "queued"

    final = await _poll_status(client, user["headers"], uploaded["document_id"])
    assert final["analysis_status"] == "completed"
    assert final["job_status"] == "completed"

    job = await client.get(f"/api/v1/jobs/{body['job_id']}", headers=user["headers"])
    assert job.status_code == 200 and job.json()["job_status"] == "completed"

    analysis = await client.get(f"/api/v1/analyses/{body['analysis_id']}", headers=user["headers"])
    assert analysis.status_code == 200 and analysis.json()["analysis_status"] == "completed"

    result = await client.get(
        f"/api/v1/documents/{uploaded['document_id']}/analysis", headers=user["headers"]
    )
    assert result.status_code == 200
    payload = result.json()
    # Step 4: pipeline ran on the (label-free) test PDF: extraction completed,
    # unknown overview fields stay null. Step 7 update: pros/cons/questions
    # may now exist, but every item must be evidence-backed (never fabricated).
    assert payload["pipeline_pending"] is False
    for item in payload["pros"] + payload["cons"]:
        assert item["page_number"] is not None
        assert item["supporting_excerpt"]
        assert (item.get("extra") or {}).get("validation_status") != "unsupported"
    assert payload["overview"]["insurer"] is None


async def test_analyse_ownership_and_invalid_id(client):
    owner = await register_user(client)
    other = await register_user(client)
    uploaded = await upload_pdf(client, owner["headers"], tag="workflow2")

    denied = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/analyse", headers=other["headers"]
    )
    assert denied.status_code == 404

    missing = await client.post(f"/api/v1/documents/{uuid.uuid4()}/analyse", headers=owner["headers"])
    assert missing.status_code == 404

    bad_job = await client.get(f"/api/v1/jobs/{uuid.uuid4()}", headers=owner["headers"])
    assert bad_job.status_code == 404
    bad_analysis = await client.get(f"/api/v1/analyses/{uuid.uuid4()}", headers=owner["headers"])
    assert bad_analysis.status_code == 404


async def test_analysis_history_endpoint(client):
    user = await register_user(client)
    uploaded = await upload_pdf(client, user["headers"], tag="history-ep")
    await client.post(f"/api/v1/documents/{uploaded['document_id']}/analyse", headers=user["headers"])
    await _poll_status(client, user["headers"], uploaded["document_id"])

    resp = await client.get("/api/v1/analyses", headers=user["headers"])
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["document_name"] == "policy.pdf"
    assert items[0]["report_available"] is False


# --- Report foundation + ask stub --------------------------------------------------


async def test_report_generation_requires_completed_analysis_but_ownership_checked(client):
    """Step 10 supersedes the Step 3 501 stub: generation is real, but a
    document without a completed analysis is refused (409, nothing
    fabricated), and other users still get 404."""
    import uuid

    user = await register_user(client)
    other = await register_user(client)
    uploaded = await upload_pdf(client, user["headers"], tag="report1")

    gen = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/report/generate", headers=user["headers"]
    )
    assert gen.status_code == 409, gen.text
    assert gen.json()["code"] in ("no_analysis", "analysis_not_ready")

    denied = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/report/generate", headers=other["headers"]
    )
    assert denied.status_code == 404

    get_rep = await client.get(f"/api/v1/reports/{uuid.uuid4()}", headers=user["headers"])
    assert get_rep.status_code == 404


async def test_ask_stub_returns_501_not_fabricated_answer(client):
    user = await register_user(client)
    uploaded = await upload_pdf(client, user["headers"], tag="ask1")
    resp = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/ask", headers=user["headers"]
    )
    assert resp.status_code == 501
    assert resp.json()["code"] == "assistant_not_ready"
