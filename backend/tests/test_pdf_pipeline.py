"""Step 4 PDF pipeline tests with a fictional synthetic dataset.

Ground truth is manually fixed in TEXT_POLICY_GROUND_TRUTH; field-level
precision/recall and page-reference accuracy are measured against it.
All documents are fictional and generated in-test with PyMuPDF.
"""

import asyncio
import uuid

import fitz
import pytest

from app.services.document_processing import ocr_service
from app.services.document_processing.text_cleaner import normalize_page_text
from tests.conftest import register_user, upload_pdf

TEXT_POLICY_GROUND_TRUTH = {
    # field_name: (expected substring, expected page)
    "insurer": ("SampleCare Insurance Ltd", 1),
    "policy_name": ("Sample Health Secure Plan", 1),
    "policy_number": ("PL-2026-00123", 1),
    "policy_type": ("Health Insurance", 1),
    "policy_start_date": ("01/04/2026", 1),
    "policy_end_date": ("31/03/2027", 1),
    "premium_amount": ("12,500", 1),
    "sum_insured": ("5,00,000", 1),
    "initial_waiting_period": ("30 days", 2),
    "copayment_percentage": ("20%", 2),
    "deductible_amount": ("5,000", 2),
}


def _add_lines(page, lines, x=56, y=72, dy=20, fontsize=11):
    for line in lines:
        page.insert_text((x, y), line, fontsize=fontsize)
        y += dy
    return y


def make_text_policy() -> bytes:
    doc = fitz.open()

    p1 = doc.new_page()
    _add_lines(p1, [
        "POLICY SCHEDULE",
        "Insurance Company: SampleCare Insurance Ltd",
        "Policy Name: Sample Health Secure Plan",
        "Policy Number: PL-2026-00123",
        "Policy Type: Health Insurance",
        "Policyholder Name: Test User",
        "Policy Start Date: 01/04/2026",
        "Policy End Date: 31/03/2027",
        "Premium Amount: Rs.12,500",
        "Sum Insured: Rs.5,00,000",
        "Policy Period: 1 year",
    ])

    p2 = doc.new_page()
    _add_lines(p2, [
        "WAITING PERIODS",
        "1. The initial waiting period is 30 days for all illnesses except accidents.",
        "2. Pre-existing diseases shall be covered after the applicable waiting",
        "period of 24 months, subject to continuous renewal of the policy.",
        "CO-PAYMENT",
        "3. The insured shall bear 20% co-payment on every claim amount.",
        "DEDUCTIBLES",
        "4. A deductible of Rs.5,000 shall apply on each and every claim.",
        "ROOM RENT",
        "5. Room rent is limited up to Rs.3,000 per day during hospitalisation.",
        "DEFINITIONS",
        "6. Hospital means a medical institution with qualified doctors and",
        "inpatient facilities.",
    ])

    p3 = doc.new_page()
    _add_lines(p3, [
        "EXCLUSIONS",
        "7. Expenses are not covered unless approved in writing by the insurer.",
        "8. Cosmetic surgery is excluded from the scope of this policy.",
        "CLAIM PROCEDURES",
        "9. The insured must notify the insurer within 24 hours of hospitalisation",
        "for any planned admission to a network hospital.",
        "10. Cashless claims are available at network hospitals after the",
        "initial waiting period is completed.",
    ])
    # Grid table: Benefit | Limit | Waiting (drawn vector lines)
    shape = p3.new_shape()
    xs = [56, 200, 360, 540]
    ys = [330, 356, 382, 408]
    for x in xs:
        shape.draw_line(fitz.Point(x, ys[0]), fitz.Point(x, ys[-1]))
    for y in ys:
        shape.draw_line(fitz.Point(xs[0], y), fitz.Point(xs[-1], y))
    shape.finish(color=(0, 0, 0), width=1)
    shape.commit()
    rows = [
        ("Benefit", "Limit", "Waiting"),
        ("Hospitalisation", "Up to Sum Insured", "30 days"),
        ("Day Care", "Rs.50,000", "None"),
    ]
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            p3.insert_text((xs[c] + 4, ys[r] + 17), val, fontsize=10)

    p4 = doc.new_page()
    _add_lines(p4, [
        "CONDITIONS",
        "11. Renewal is guaranteed subject to timely payment of premium.",
        "12. Day-care procedures are covered when performed at a network hospital.",
    ])
    return doc.tobytes()


def make_scanned_policy() -> bytes:
    src = fitz.open()
    page = src.new_page()
    page.insert_text((72, 100), "Scanned sample clause: waiting period is 45 days for illnesses.", fontsize=13)
    pix = page.get_pixmap(dpi=150)
    out = fitz.open()
    img_page = out.new_page(width=pix.width, height=pix.height)
    img_page.insert_image(img_page.rect, pixmap=pix)
    data = out.tobytes()
    src.close(); out.close()
    return data


def make_encrypted_policy() -> bytes:
    import tempfile

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret fictional policy", fontsize=12)
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = tmp.name
    doc.save(
        tmp_path,
        encryption=fitz.PDF_ENCRYPT_AES_256,
        user_pw="test123",
        owner_pw="owner123",
    )
    doc.close()
    with open(tmp_path, "rb") as fh:
        return fh.read()


async def _upload_and_run(client, headers, data: bytes, filename="policy.pdf"):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": (filename, data, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    document_id = resp.json()["document_id"]
    started = await client.post(f"/api/v1/documents/{document_id}/analyse", headers=headers)
    assert started.status_code == 202, started.text
    return document_id


async def _poll_document_status(client, headers, document_id, timeout=40):
    last = None
    for _ in range(int(timeout * 2)):
        resp = await client.get(f"/api/v1/documents/{document_id}/status", headers=headers)
        assert resp.status_code == 200, resp.text
        last = resp.json()
        if last["document_status"] in ("completed", "failed", "review_required"):
            return last
        await asyncio.sleep(0.5)
    raise AssertionError(f"document did not finish: {last}")


# --- Text cleaner unit tests ----------------------------------------------------


def test_cleaner_preserves_negation_amounts_and_numbering():
    original = (
        "3.2 Expenses are not covered unless approved.\n"
        "Premium payable is \u20b912,500 (20% co-payment) for hospi-\n"
        "talisation during the policy."
    )
    normalized, _, _ = normalize_page_text(original)
    assert "not covered unless" in normalized
    assert "\u20b912,500" in normalized
    assert "20%" in normalized
    assert "3.2" in normalized
    assert "hospitalisation" in normalized  # hyphen line-break rejoined


# --- OCR unit test (engine mocked; binary unavailable in sandbox) ---------------


def test_ocr_service_records_confidence(monkeypatch):
    import app.services.document_processing.ocr_service as ocr

    monkeypatch.setattr(ocr, "tesseract_available", lambda: True)

    class Pix:
        width, height, samples = 2, 2, b"\x00" * 12

    fake_page = type("P", (), {"get_pixmap": lambda self, matrix=None: Pix()})()

    import pytesseract
    monkeypatch.setattr(
        pytesseract,
        "image_to_data",
        lambda *a, **k: {"text": ["waiting", "period", "45", "days"],
                         "conf": ["90", "80", "-1", "70"]},
    )
    result = ocr.ocr_page(fake_page)
    assert "waiting" in result.text and "45" in result.text
    assert result.engine.startswith("tesseract")
    assert result.confidence is not None and 0 <= result.confidence <= 100


# --- Full pipeline: text policy ---------------------------------------------------


async def test_text_policy_pipeline_end_to_end(client):
    user = await register_user(client)
    document_id = await _upload_and_run(client, user["headers"], make_text_policy(), "health-policy.pdf")
    status = await _poll_document_status(client, user["headers"], document_id)
    assert status["document_status"] == "completed", status
    assert status["extraction_status"] == "completed"
    assert status["processing_stage"] == "completed"

    pages = await client.get(f"/api/v1/documents/{document_id}/pages", headers=user["headers"])
    assert pages.status_code == 200
    assert pages.json()["total_pages"] == 4
    assert "SampleCare" in pages.json()["pages"][0]["normalized_text"]

    sections = await client.get(f"/api/v1/documents/{document_id}/sections", headers=user["headers"])
    categories = {s["category"] for s in sections.json()}
    assert {"policy_schedule", "waiting_periods", "exclusions", "claim_procedures"} <= categories

    clauses = await client.get(
        f"/api/v1/documents/{document_id}/clauses?page_size=200", headers=user["headers"]
    )
    clause_texts = clauses.json()
    assert len(clause_texts) >= 8
    # Negation-bearing condition stays intact in ONE clause with its page.
    negation = [c for c in clause_texts if "not covered unless" in c["text"]]
    assert len(negation) == 1 and negation[0]["page_number"] == 3
    print(f"\n[step4] clauses segmented: {len(clause_texts)}")

    fields_resp = await client.get(
        f"/api/v1/documents/{document_id}/extracted-fields", headers=user["headers"]
    )
    assert fields_resp.status_code == 200
    fields = fields_resp.json()
    by_name = {}
    for f in fields:
        by_name.setdefault(f["field_name"], f)

    # Measured against manually verified ground truth.
    correct = 0
    page_correct = 0
    for name, (expected_sub, expected_page) in TEXT_POLICY_GROUND_TRUTH.items():
        field = by_name.get(name)
        assert field is not None, f"missing field row: {name}"
        assert field["validation_status"] == "extracted", f"{name} not extracted: {field}"
        if expected_sub in (field["value"] or ""):
            correct += 1
        if field["page_number"] == expected_page:
            page_correct += 1
    total = len(TEXT_POLICY_GROUND_TRUTH)
    precision = correct / total  # rows are deduplicated scalars: found-correct / expected
    recall = correct / total
    page_accuracy = page_correct / total
    print(f"[step4] field exact-substring accuracy={correct}/{total} "
          f"precision={precision:.2f} recall={recall:.2f} page-ref={page_accuracy:.2f}")
    assert correct >= 10, f"only {correct}/{total} ground-truth fields extracted"
    assert page_accuracy == 1.0

    # Absence is explicit, never guessed.
    assert by_name["maternity_coverage"]["validation_status"] == "not_found"
    assert by_name["maternity_coverage"]["value"] is None

    # Result endpoint now carries the extracted overview (no pros/cons yet).
    result = await client.get(
        f"/api/v1/documents/{document_id}/analysis", headers=user["headers"]
    )
    assert result.json()["pipeline_pending"] is False
    assert result.json()["overview"]["insurer"] == "SampleCare Insurance Ltd"
    assert "12,500" in result.json()["overview"]["premium"]
    # Step 7: pros/cons now populated from evidence-backed Step 6 findings;
    # every item must carry a page reference, excerpt and non-unsupported
    # validation status (never fabricated).
    for item in result.json()["pros"] + result.json()["cons"]:
        assert item["page_number"] is not None
        assert item["supporting_excerpt"]
        assert (item.get("extra") or {}).get("validation_status") != "unsupported"

    # Processing logs show the granular stages.
    detail = await client.get(
        f"/api/v1/documents/{document_id}/processing-status", headers=user["headers"]
    )
    stages = {log["stage"] for log in detail.json()["logs"]}
    assert {"validating", "extracting_text", "segmenting_clauses", "extracting_fields", "completed"} <= stages

    # Tables: drawn grid should be detected with headers preserved.
    tables = await client.get(f"/api/v1/documents/{document_id}/tables", headers=user["headers"])
    assert tables.status_code == 200
    print(f"[step4] tables detected: {len(tables.json())}")
    assert len(tables.json()) >= 1
    assert tables.json()[0]["headers"][:1] == ["Benefit"]


async def test_scanned_page_detection_and_ocr_fallback(client):
    user = await register_user(client)
    document_id = await _upload_and_run(client, user["headers"], make_scanned_policy(), "scanned.pdf")
    status = await _poll_document_status(client, user["headers"], document_id)

    pages = await client.get(f"/api/v1/documents/{document_id}/pages", headers=user["headers"])
    page = pages.json()["pages"][0]
    print(f"[step4] scanned page: method={page['extraction_method']} status={page['extraction_status']} "
          f"ocr_available={ocr_service.tesseract_available()}")
    if ocr_service.tesseract_available():
        assert status["document_status"] == "completed"
        assert page["extraction_status"] == "ocr_applied"
        assert "45" in page["normalized_text"]
        assert page["ocr_engine"] and page["ocr_confidence"] is not None
    else:
        # Sandbox has no Tesseract binary: page is honestly marked for OCR
        # review instead of being silently skipped or faked.
        assert status["document_status"] == "review_required"
        assert page["extraction_status"] == "needs_ocr"
        assert page["normalized_text"].strip() == ""


async def test_corrupted_pdf_fails_safely(client):
    user = await register_user(client)
    document_id = await _upload_and_run(
        client, user["headers"], b"%PDF-1.4 this is not really a pdf at all {{{", "corrupt.pdf"
    )
    status = await _poll_document_status(client, user["headers"], document_id)
    assert status["document_status"] == "failed"
    assert status["error_code"] in ("pdf_corrupt", "pdf_no_pages")


async def test_encrypted_pdf_rejected_gracefully(client):
    user = await register_user(client)
    document_id = await _upload_and_run(client, user["headers"], make_encrypted_policy(), "encrypted.pdf")
    status = await _poll_document_status(client, user["headers"], document_id)
    assert status["document_status"] == "failed"
    assert status["error_code"] == "pdf_encrypted"


async def test_missing_information_is_explicit_not_guessed(client):
    user = await register_user(client)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "A short fictional note with no policy details.", fontsize=12)
    document_id = await _upload_and_run(client, user["headers"], doc.tobytes(), "sparse.pdf")
    status = await _poll_document_status(client, user["headers"], document_id)
    assert status["document_status"] == "completed"

    fields = (await client.get(f"/api/v1/documents/{document_id}/extracted-fields", headers=user["headers"])).json()
    by_name = {f["field_name"]: f for f in fields}
    assert by_name["premium_amount"]["validation_status"] == "not_found"
    assert by_name["copayment_percentage"]["value"] is None  # never inferred as "no co-payment"

    result = await client.get(f"/api/v1/documents/{document_id}/analysis", headers=user["headers"])
    assert result.json()["overview"]["insurer"] is None


async def test_extraction_endpoints_ownership_and_reprocess(client):
    owner = await register_user(client)
    other = await register_user(client)
    document_id = await _upload_and_run(client, owner["headers"], make_text_policy(), "owned.pdf")
    await _poll_document_status(client, owner["headers"], document_id)

    for suffix in ("pages", "sections", "clauses", "extracted-fields", "processing-status"):
        denied = await client.get(f"/api/v1/documents/{document_id}/{suffix}", headers=other["headers"])
        assert denied.status_code == 404, suffix
    missing = await client.get(f"/api/v1/documents/{uuid.uuid4()}/pages", headers=owner["headers"])
    assert missing.status_code == 404

    # Reprocess creates a NEW analysis attempt and completes again.
    analyses_before = (await client.get("/api/v1/analyses", headers=owner["headers"])).json()
    resp = await client.post(f"/api/v1/documents/{document_id}/reprocess", headers=owner["headers"])
    assert resp.status_code == 202, resp.text
    new_analysis_id = resp.json()["analysis_id"]
    assert new_analysis_id not in {a["id"] for a in analyses_before}
    await _poll_document_status(client, owner["headers"], document_id)
    fields = await client.get(f"/api/v1/documents/{document_id}/extracted-fields", headers=owner["headers"])
    assert fields.status_code == 200 and len(fields.json()) >= 30
