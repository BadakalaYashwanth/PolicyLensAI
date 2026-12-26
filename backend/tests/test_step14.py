"""Step 14 tests: multilingual AI + report generation (§12/§13).

Covers: language-code validation + preference persistence, glossary /
string completeness, script-based detection, numeric-consistency
validation (20% must stay 20%), deterministic statement translation in
all 9 Indic languages, honest English fallback for free text, dual
evidence on the analysis API (originals never overwritten), localized
PDF reports (text extraction assertions), Telugu assistant answers
with English evidence preserved, localized email/WhatsApp previews,
invalid-language rejection, and cross-user isolation.

The fictional rich_policy() fixture (test_step8) contains a 20%
co-payment, a 30-day initial waiting period and a 24-month
pre-existing-disease waiting period — the exact values the numeric
guards must preserve.
"""

import asyncio

import pytest

from tests.conftest import register_user  # noqa: F401
from tests.test_step8 import _upload_run, rich_policy

from app.services import translation_service as ts


# ---------------------------------------------------------------------------
# Unit: validation, glossary, detection, numeric guards
# ---------------------------------------------------------------------------


def test_language_validation():
    assert ts.validate_language("te") == "te"
    assert ts.validate_language("TE") == "te"
    assert ts.validate_language("hi-IN") == "hi"
    assert ts.validate_language(None) == "en"
    assert ts.validate_language("") == "en"
    with pytest.raises(Exception):
        ts.validate_language("xx")
    with pytest.raises(Exception):
        ts.validate_language("klingon")


def test_glossary_and_strings_complete():
    for key, row in ts.GLOSSARY.items():
        assert set(row) == set(ts.LANG_ORDER), key
        assert all(row.values()), key
    for key, row in ts.STRINGS.items():
        assert set(row) == set(ts.LANG_ORDER), key
    for key, row in ts.QUESTION_PHRASES.items():
        assert set(row) == set(ts.LANG_ORDER), key
    # Spot-check protected terminology (transliteration is intentional
    # where Indian insurance practice speaks the English term).
    assert ts.GLOSSARY["co-payment"]["te"] == "కో-పేమెంట్"
    assert ts.GLOSSARY["co-payment"]["hi"] == "सह-भुगतान"
    assert "கட்டணம்" in ts.GLOSSARY["co-payment"]["ta"]
    assert ts.GLOSSARY["waiting period"]["ml"] == "കാത്തിരിപ്പ് കാലയളവ്"


def test_detection_scripts():
    cases = {
        "ఈ పాలసీలో కో-పేమెంట్ ఎంత?": "te",
        "इस पॉलिसी में प्रतीक्षा अवधि कितनी है?": "hi",
        "या पॉलिसीमध्ये प्रतीक्षा कालावधी किती आहे?": "mr",
        "இந்தக் கொள்கையில் காத்திருப்பு காலம் எவ்வளவு?": "ta",
        "ಈ ಪಾಲಿಸಿಯಲ್ಲಿ ಕಾಯುವ ಅವಧಿ ಎಷ್ಟು?": "kn",
        "ഈ പോളിസിയിൽ കാത്തിരിപ്പ് കാലയളവ് എത്രയാണ്?": "ml",
        "এই পলিসিতে অপেক্ষাকাল কত?": "bn",
        "આ પૉલિસીમાં રાહનો ગાળો કેટલો છે?": "gu",
        "ਇਸ ਪਾਲਿਸੀ ਵਿੱਚ ਉਡੀਕ ਮਿਆਦ ਕਿੰਨੀ ਹੈ?": "pa",
        "What is the waiting period?": "en",
    }
    for text, expected in cases.items():
        assert ts.detect_language(text).language == expected, text


def test_numeric_consistency_guard():
    src = "The policy states a co-payment of 20% (Clause 4.2), premium Rs. 25,000."
    ok = "పాలసీ 20% కో-పేమెంట్‌ను పేర్కొంది (Clause 4.2), ప్రీమియం Rs. 25,000."
    assert ts.validate_translation(src, ok)["ok"]
    bad_number = ok.replace("20%", "25%")
    assert not ts.validate_translation(src, bad_number)["ok"]
    bad_clause = ok.replace("4.2", "4.3")
    assert not ts.validate_translation(src, bad_clause)["ok"]
    missing = "పాలసీ కో-పేమెంట్‌ను పేర్కొంది."
    assert not ts.validate_translation(src, missing)["ok"]


async def test_deterministic_translation_all_languages_preserves_numbers():
    statement = "The policy states a co-payment of 20%."
    for lang in ts.LANG_ORDER:
        result = await ts.translate_text(statement, lang)
        assert "20%" in result.text, lang
        if lang == "en":
            assert result.status == "source"
        else:
            assert result.status == "deterministic_template", lang
            assert result.text != statement, lang
    waiting = "The policy states a waiting period of 36 months for pre-existing diseases."
    for lang in ("te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa"):
        result = await ts.translate_text(waiting, lang)
        assert "36" in result.text, lang
        assert result.status == "deterministic_template", lang


async def test_free_text_falls_back_honestly_without_llm():
    # No LLM is configured in tests: free text must come back unchanged
    # and labelled fallback_english — never a fabricated translation.
    text = "Treatment for cataract surgery is covered up to USD 5,000 per policy year."
    result = await ts.translate_text(text, "te")
    assert result.status == "fallback_english"
    assert result.text == text


def test_question_templates_localize_frame_keep_values():
    q = ts.localize_question("missing", "ta", "Sum insured")
    assert "Sum insured" in q  # value carried verbatim
    assert q != ts.localize_question("missing", "en", "Sum insured")
    # Telugu question maps back to canonical English evidence terms.
    mapped = ts.question_to_english_terms("ముందుగా ఉన్న వ్యాధులకు వేచి ఉండే కాలం ఎంత?", "te")
    assert "waiting period" in mapped


def test_pdf_renders_every_language_with_numbers_intact():
    import fitz

    from app.services.reporting.data import (
        EvidenceView,
        FindingView,
        ReportData,
        localize_report_data,
    )
    from app.services.reporting.pdf import render_report

    def sample():
        f = FindingView(
            title="Co-payment stated in policy",
            explanation="The policy states a co-payment of 20%.",
            importance="You pay 20% yourself.",
            related_condition=None,
            excerpt="The insured shall bear 20% of each claim.",
            page_number=4,
            clause_reference="Clause 4.2",
            section_name="Benefits",
            category="co_payment",
            priority="high",
            validation_status="verified",
        )
        return ReportData(
            report_id="rpt-test", report_type="full", version=1,
            document_id="doc-1", document_name="sample.pdf", analysis_id="ana-1",
            generated_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
            overview={"insurer": "Example Insurance", "sum_insured": "Rs. 5,00,000"},
            pros=[f], cons=[f], questions=[], waiting_periods=[],
            exclusions=[], conditions=[f],
            evidence=[EvidenceView(
                excerpt="The insured shall bear 20% of each claim.",
                page_number=4, clause_reference="Clause 4.2",
                section_name="Benefits", validation_status="verified",
            )],
        )

    for lang in ("te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa"):
        data = sample()
        localize_report_data(data, lang)
        pdf = render_report(data)
        assert pdf.startswith(b"%PDF-"), lang
        doc = fitz.open(stream=pdf, filetype="pdf")
        text = "".join(page.get_text() for page in doc)
        assert "20%" in text, lang
        assert "Clause 4.2" in text, lang
        assert "bear 20%" in text, lang  # original evidence verbatim
        assert doc.page_count >= 1, lang


# ---------------------------------------------------------------------------
# API: preference persistence + validation
# ---------------------------------------------------------------------------


async def test_preference_persistence_and_validation(client):
    user = await register_user(client)
    me = await client.get("/api/v1/auth/me", headers=user["headers"])
    assert me.status_code == 200
    assert me.json()["preferred_language"] == "en"

    upd = await client.patch(
        "/api/v1/auth/me/language", headers=user["headers"], json={"language": "te"}
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["preferred_language"] == "te"

    me2 = await client.get("/api/v1/auth/me", headers=user["headers"])
    assert me2.json()["preferred_language"] == "te"

    bad = await client.patch(
        "/api/v1/auth/me/language", headers=user["headers"], json={"language": "xx"}
    )
    assert bad.status_code == 422


# ---------------------------------------------------------------------------
# API: analysis dual evidence + localized report + delivery previews
# ---------------------------------------------------------------------------


async def _wait_report_ready(client, headers, report_id):
    for _ in range(60):
        resp = await client.get(f"/api/v1/reports/{report_id}", headers=headers)
        assert resp.status_code == 200, resp.text
        if resp.json()["status"] == "ready":
            return resp.json()
        await asyncio.sleep(0.5)
    raise AssertionError("report not ready in time")


async def test_analysis_report_and_delivery_localization(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id, _analysis_id = await _upload_run(client, headers, rich_policy())

    # English baseline: originals only, no translated twins.
    en = await client.get(f"/api/v1/documents/{document_id}/analysis", headers=headers)
    assert en.status_code == 200, en.text
    en_body = en.json()
    assert en_body["language"] == "en"
    assert en_body["translation_status"] == "source"
    assert en_body["pros"] or en_body["cons"]

    # Telugu: localized twins present, originals untouched, numbers kept.
    te = await client.get(
        f"/api/v1/documents/{document_id}/analysis?language=te", headers=headers
    )
    assert te.status_code == 200, te.text
    te_body = te.json()
    assert te_body["language"] == "te"
    assert te_body["translation_status"] in (
        "deterministic_template", "fallback_english", "machine_translation",
    )
    all_findings = te_body["pros"] + te_body["cons"]
    copay = [f for f in all_findings if "co-payment" in (f["title"] or "").lower()]
    assert copay, "expected a co-payment finding"
    f = next((x for x in copay if "20%" in x["explanation"]), copay[0])
    assert f["explanation"].startswith("The policy states a co-payment")
    assert f["translated_explanation"] and "20%" in f["translated_explanation"]
    assert f["translated_explanation"] != f["explanation"]
    assert f["translation_status"] == "deterministic_template"
    if f["supporting_excerpt"]:
        assert "20%" in f["supporting_excerpt"]  # original evidence verbatim

    # Questions are localized frames where the template is known.
    questions = te_body["questions"]
    if questions:
        localized_qs = [
            q for q in questions
            if q.get("translated_explanation") and q["translated_explanation"] != q["explanation"]
        ]
        assert localized_qs, "expected at least one localized question"

    # Invalid language rejected by the backend.
    bad = await client.get(
        f"/api/v1/documents/{document_id}/analysis?language=xx", headers=headers
    )
    assert bad.status_code == 422

    # Localized report: Telugu PDF with preserved numbers + original excerpt.
    gen = await client.post(
        "/api/v1/reports/generate",
        headers=headers,
        json={
            "document_id": document_id, "report_type": "full",
            "format": "pdf", "language": "te",
        },
    )
    assert gen.status_code == 202, gen.text
    report = gen.json()
    assert report["language"] == "te"
    ready = await _wait_report_ready(client, headers, report["id"])
    assert ready["translation_status"] in (
        "deterministic_template", "fallback_english", "machine_translation",
    )
    assert ready["original_language"] == "en"

    dl = await client.get(f"/api/v1/reports/{report['id']}/download", headers=headers)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")
    import fitz

    text = "".join(p.get_text() for p in fitz.open(stream=dl.content, filetype="pdf"))
    assert "20%" in text
    assert "Clause" in text or "కో-పేమెంట్" in text

    # Email preview localized (no provider call at preview stage).
    ep = await client.post(
        "/api/v1/email/preview",
        headers=headers,
        json={
            "report_id": report["id"],
            "recipient_email": "reader@example.com",
            "language": "te",
        },
    )
    assert ep.status_code == 201, ep.text
    preview = ep.json()["preview"]
    assert preview["language"] == "te"
    assert "విశ్లేషణ" in preview["subject"]
    assert "పాలసీ" in (preview["message"] or "")

    # WhatsApp preview localized to Hindi.
    wp = await client.post(
        "/api/v1/whatsapp/preview",
        headers=headers,
        json={
            "report_id": report["id"],
            "recipient_phone": "+919876543210",
            "language": "hi",
        },
    )
    assert wp.status_code == 201, wp.text
    wpreview = wp.json()["preview"]
    assert wpreview["language"] == "hi"
    assert any("\u0900" <= ch <= "\u097F" for ch in (wpreview["message"] or ""))

    # Cross-user isolation holds for localized reads too.
    other = await register_user(client)
    denied = await client.get(
        f"/api/v1/documents/{document_id}/analysis?language=te",
        headers=other["headers"],
    )
    assert denied.status_code == 404


# ---------------------------------------------------------------------------
# API: multilingual assistant
# ---------------------------------------------------------------------------


async def test_assistant_telugu_answers_with_english_evidence(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())

    conv = await client.post(
        "/api/v1/assistant/conversations",
        headers=headers,
        json={"document_id": document_id, "language": "te"},
    )
    assert conv.status_code == 201, conv.text
    assert conv.json()["language"] == "te"
    conversation_id = conv.json()["id"]
    # Suggestions are localized too.
    assert any("వేచి" in s for s in conv.json()["initial_suggestions"])

    # Telugu question → Telugu answer, value preserved, evidence original.
    msg = await client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "ముందుగా ఉన్న వ్యాధులకు వేచి ఉండే కాలం ఎంత?", "language": "te"},
    )
    assert msg.status_code == 200, msg.text
    body = msg.json()
    assistant = body["assistant_message"]
    assert assistant["language"] == "te"
    assert any("\u0C00" <= ch <= "\u0C7F" for ch in assistant["content"]), assistant["content"]
    assert "24" in assistant["content"]  # PED waiting period preserved
    for ev in assistant["evidence"]:
        excerpt = ev.get("excerpt") or ""
        # Evidence quotes stay in the original (English) wording.
        assert not any("\u0C00" <= ch <= "\u0C7F" for ch in excerpt)

    # Invalid language on a message is rejected.
    bad = await client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "hello", "language": "xx"},
    )
    assert bad.status_code == 422

    # English question with explicit Telugu selection also answers in Telugu.
    msg2 = await client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "What is the co-payment percentage?", "language": "te"},
    )
    assert msg2.status_code == 200, msg2.text
    a2 = msg2.json()["assistant_message"]
    assert "20%" in a2["content"]
    assert any("\u0C00" <= ch <= "\u0C7F" for ch in a2["content"])
