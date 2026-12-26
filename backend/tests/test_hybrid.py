"""Step 6 tests: hybrid engine units + API end-to-end (fictional policies only)."""

import asyncio
from types import SimpleNamespace

import fitz
import pytest

from app.services.insurance_analysis.context import AnalysisContext, ClauseContext
from app.services.insurance_analysis.conflict_detector import detect_conflicts
from app.services.insurance_analysis.evidence_validator import validate_result
from app.services.insurance_analysis.llm_explainer import (
    OpenAICompatibleExplainer,
    TemplateExplainer,
)
from app.services.insurance_analysis.rag_retriever import DocumentRagRetriever
from app.services.insurance_analysis.rule_executor import execute_rules
from app.services.insurance_analysis.rule_registry import EvidenceRef, RuleResult
from tests.conftest import register_user


def _cc(cid, page, text, labels_probs=None, entities=None, review=False, clause_number=None):
    clause = SimpleNamespace(
        id=cid, page_number=page, original_text=text, normalized_text=text,
        clause_number=clause_number,
    )
    prediction = None
    if labels_probs is not None:
        prediction = SimpleNamespace(
            predicted_labels=[
                {"label": label, "probability": prob} for label, prob in labels_probs
            ],
            entities=entities or [],
            review_required=review,
            top_label=labels_probs[0][0] if labels_probs else None,
            top_probability=labels_probs[0][1] if labels_probs else None,
            model_version="1.0.0",
        )
    return ClauseContext(clause=clause, prediction=prediction)


def _ctx(clauses, fields=None):
    return AnalysisContext(
        document=SimpleNamespace(id="doc-1"),
        analysis=SimpleNamespace(id="an-1"),
        clauses=clauses,
        fields=fields or {},
        max_page=max((c.clause.page_number for c in clauses), default=0),
        model_version="1.0.0",
    )


def _ent(type_, value, text):
    start = text.index(value)
    return {"type": type_, "value": value, "start": start, "end": start + len(value)}


# --- rule engine units ----------------------------------------------------------

def test_waiting_period_rules_separate_scopes():
    t1 = "The initial waiting period is 30 days for all illnesses."
    t2 = "Pre-existing diseases are covered after a waiting period of 24 months."
    ctx = _ctx([
        _cc("c1", 1, t1, [("waiting_period", 0.99)],
            [_ent("WAITING_PERIOD", "30 days", t1)]),
        _cc("c2", 1, t2, [("waiting_period", 0.98), ("coverage", 0.9)],
            [_ent("DURATION", "24 months", t2)]),
    ])
    results, _ = execute_rules(ctx)
    by_rule = {r.rule_id: r for r in results}
    assert by_rule["WAITING_INITIAL_001"].extracted_value == "30 days"
    assert by_rule["WAITING_PREEXISTING_002"].extracted_value == "24 months"
    assert "WAITING_DISEASE_003" not in by_rule


def test_copayment_deductible_roomrent_sublimit_rules():
    t1 = "The insured shall pay a co-payment of 20% on every claim after the age of 65 years."
    t2 = "A deductible of Rs.5,000 shall apply on each claim."
    t3 = "Room rent is limited to Rs.3,000 per day."
    t4 = "Cataract treatment is payable up to a sub-limit of Rs.25,000."
    ctx = _ctx([
        _cc("c1", 2, t1, [("co_payment", 0.97)],
            [_ent("PERCENTAGE", "20%", t1), _ent("AGE", "65 years", t1)]),
        _cc("c2", 2, t2, [("deductible", 0.96)], [_ent("DEDUCTIBLE", "Rs.5,000", t2)]),
        _cc("c3", 3, t3, [("room_rent_limit", 0.95)], [_ent("MONEY", "Rs.3,000", t3)]),
        _cc("c4", 3, t4, [("sub_limit", 0.94)],
            [_ent("MONEY", "Rs.25,000", t4), _ent("DISEASE", "Cataract", t4)]),
    ])
    results, _ = execute_rules(ctx)
    by_rule = {r.rule_id: r for r in results}
    assert by_rule["COPAYMENT_001"].extracted_value == "20%"
    assert by_rule["COPAYMENT_001"].detail["age_condition"] == "65 years"
    assert by_rule["DEDUCTIBLE_001"].extracted_value == "Rs.5,000"
    assert by_rule["DEDUCTIBLE_001"].detail["frequency_stated"] == "each claim"
    assert by_rule["ROOM_RENT_001"].detail["per_day_basis"] is True
    assert by_rule["SUBLIMIT_001"].detail["disease_or_treatment"] == "Cataract"


def test_missing_information_never_claims_absence():
    ctx = _ctx([_cc("c1", 1, "Welcome to your policy document.", [], [])])
    results, executions = execute_rules(ctx)
    missing = [r for r in results if r.category == "missing_information"]
    assert {r.rule_id for r in missing} >= {
        "MISSING_SUM_INSURED_001", "MISSING_COPAYMENT_003", "MISSING_WAITING_005"
    }
    for r in missing:
        assert r.evidence_status == "not_found"
        s = r.statement.lower()
        assert "not proof" in s or "could not be located" in s or "could be located" in s
    # not_matched executions exist and carry the anti-proof disclaimer
    nm = [e for e in executions if e["status"] == "not_matched"]
    assert nm and all("NOT proof" in e["detail"]["reason"] for e in nm)


def test_low_confidence_prediction_routes_to_review():
    t = "A deductible of Rs.5,000 shall apply."
    ctx = _ctx([_cc("c1", 1, t, [("deductible", 0.4)], [_ent("DEDUCTIBLE", "Rs.5,000", t)], review=True)])
    results, _ = execute_rules(ctx)
    ded = [r for r in results if r.rule_id == "DEDUCTIBLE_001"]
    assert ded and ded[0].status == "requires_review"


# --- evidence validation ---------------------------------------------------------

def _result(excerpt, clause_id="c1", page=1):
    return RuleResult(
        rule_id="DEDUCTIBLE_001", category="deductible", status="matched",
        title="Deductible", extracted_value="Rs.5,000",
        evidence_status="explicitly_stated",
        evidence=[EvidenceRef(clause_id=clause_id, page_number=page, excerpt=excerpt)],
        clause_id=clause_id, page_number=page, statement="Deductible stated.",
    )


def test_validator_excerpt_mismatch_is_unsupported():
    text = "A deductible of Rs.5,000 shall apply."
    ctx = _ctx([_cc("c1", 1, text, [("deductible", 0.9)], [])])
    retriever = DocumentRagRetriever(ctx)
    outcome = validate_result(ctx, _result("invented excerpt not in policy"), retriever)
    assert outcome.status == "unsupported"
    assert outcome.requires_review is True


def test_validator_verified_and_partial():
    text = "A deductible of Rs.5,000 shall apply."
    ctx = _ctx([_cc("c1", 1, text, [("deductible", 0.95)], [])])
    retriever = DocumentRagRetriever(ctx)
    outcome = validate_result(ctx, _result(text), retriever)
    assert outcome.status == "verified_excerpt"

    ctx_low = _ctx([_cc("c1", 1, text, [("deductible", 0.95)], [], review=True)])
    outcome2 = validate_result(ctx_low, _result(text), DocumentRagRetriever(ctx_low))
    assert outcome2.status == "partially_supported"


def test_validator_missing_info_requires_review():
    ctx = _ctx([_cc("c1", 1, "Hello.", [], [])])
    r = RuleResult(
        rule_id="MISSING_X", category="missing_information", status="insufficient_evidence",
        title="Missing", extracted_value=None, evidence_status="not_found",
        evidence=[], statement="not located",
    )
    outcome = validate_result(ctx, r, DocumentRagRetriever(ctx))
    assert outcome.status == "requires_human_review"


# --- RAG retrieval -----------------------------------------------------------------

def test_retriever_related_and_cross_reference():
    t1 = "Hospitalization is covered up to Rs.5,00,000, subject to Clause 4.2."
    t2 = "The amount in Clause 4.2 shall not include cosmetic treatment expenses."
    ctx = _ctx([
        _cc("c1", 1, t1, [("coverage", 0.9)], [], clause_number="4.1"),
        _cc("c2", 2, t2, [("exclusion", 0.92)], [], clause_number="4.2"),
    ])
    retriever = DocumentRagRetriever(ctx)
    hits = retriever.retrieve("cosmetic treatment exclusion", top_k=2)
    assert hits and hits[0]["clause_id"] == "c2"
    cross = retriever.resolve_cross_references(ctx.clauses[0])
    assert cross and cross[0]["clause_id"] == "c2"
    assert retriever.diagnostics()["documents_searched"] == 1


# --- conflict detection --------------------------------------------------------------

def test_conflict_generic_waiting_values():
    t1 = "The initial waiting period is 30 days."
    t2 = "No claim shall be admissible during the first 60 days of this policy."
    ctx = _ctx([
        _cc("c1", 1, t1, [("waiting_period", 0.9)], [_ent("WAITING_PERIOD", "30 days", t1)]),
        _cc("c2", 2, t2, [("waiting_period", 0.9)], [_ent("WAITING_PERIOD", "60 days", t2)]),
    ])
    drafts, involved = detect_conflicts(ctx)
    assert any(d.conflict_type == "waiting_period_values_differ" for d in drafts)
    assert involved == {"c1", "c2"}


def test_no_conflict_ped_vs_initial():
    t1 = "The initial waiting period is 30 days."
    t2 = "Pre-existing diseases are covered after a waiting period of 24 months."
    ctx = _ctx([
        _cc("c1", 1, t1, [("waiting_period", 0.9)], [_ent("WAITING_PERIOD", "30 days", t1)]),
        _cc("c2", 1, t2, [("waiting_period", 0.9)], [_ent("DURATION", "24 months", t2)]),
    ])
    drafts, _ = detect_conflicts(ctx)
    assert not any(d.conflict_type == "waiting_period_values_differ" for d in drafts)


def test_conflict_coverage_vs_exclusion_same_disease():
    t1 = "Cataract treatment is covered under this policy up to Rs.25,000."
    t2 = "Expenses for cataract surgery are excluded unless the insured is over 60 years."
    t1 = "Cataract treatment is covered under this policy."
    t2 = "Expenses for cataract are excluded under this policy."
    ctx = _ctx([
        _cc("c1", 1, t1, [("coverage", 0.9)], [_ent("DISEASE", "Cataract", t1)]),
        _cc("c2", 2, t2, [("exclusion", 0.9)], [_ent("DISEASE", "cataract", t2)]),
    ])
    drafts, _ = detect_conflicts(ctx)
    hits = [d for d in drafts if d.conflict_type == "coverage_vs_exclusion_same_condition"]
    assert hits and hits[0].severity == "high"


# --- explainer -------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_template_explainer_uses_only_evidence_values():
    ctx_text = "A deductible of Rs.5,000 shall apply on each claim."
    result = RuleResult(
        rule_id="DEDUCTIBLE_001", category="deductible", status="matched",
        title="Deductible stated", extracted_value="Rs.5,000",
        evidence_status="explicitly_stated",
        evidence=[EvidenceRef("c1", 1, ctx_text)],
        statement="The policy states a deductible of Rs.5,000 (each claim).",
    )
    out = await TemplateExplainer().explain(result, "verified_excerpt", [])
    assert "Rs.5,000" in out.detailed_explanation
    assert "Rs.99" not in out.detailed_explanation


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeClient:
    payload = {}

    def __init__(self, *a, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        return _FakeResp(self.payload)


@pytest.mark.asyncio
async def test_llm_explainer_rejects_invented_numbers(monkeypatch):
    import app.services.insurance_analysis.llm_explainer as le

    result = RuleResult(
        rule_id="DEDUCTIBLE_001", category="deductible", status="matched",
        title="Deductible stated", extracted_value="Rs.5,000",
        evidence_status="explicitly_stated",
        evidence=[EvidenceRef("c1", 1, "A deductible of Rs.5,000 shall apply.")],
        statement="The policy states a deductible of Rs.5,000.",
    )
    explainer = OpenAICompatibleExplainer(api_key="test", base_url="http://x/v1", model="m")

    # Invented amount -> numeric guard falls back to template
    _FakeClient.payload = {"choices": [{"message": {"content":
        '{"summary": "Deductible is Rs.99,999.", "detailed_explanation": "You must pay Rs.99,999."}'}}]}
    monkeypatch.setattr(le.httpx, "AsyncClient", _FakeClient)
    out = await explainer.explain(result, "verified_excerpt", [])
    assert "99,999" not in out.detailed_explanation

    # Grounded amount -> accepted
    _FakeClient.payload = {"choices": [{"message": {"content":
        '{"summary": "Policy states Rs.5,000 deductible.", "detailed_explanation": "The clause states a deductible of Rs.5,000."}'}}]}
    out2 = await explainer.explain(result, "verified_excerpt", [])
    assert out2.summary.startswith("Policy states")


# --- API end-to-end ----------------------------------------------------------------------

def _pdf(pages_lines: list[list[str]]) -> bytes:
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
            "1. The initial waiting period is 30 days for all illnesses.",
            "2. Pre-existing diseases are covered after a waiting period of 24 months.",
            "3. The insured shall pay a co-payment of 20% on every claim.",
        ],
        [
            "4. A deductible of Rs.5,000 shall apply on each claim.",
            "5. Room rent is limited to Rs.3,000 per day of hospitalization.",
            "6. Expenses for cosmetic surgery are excluded under this policy.",
            "7. The insured must intimate a claim within 24 hours of hospitalization.",
        ],
    ])


def conflict_policy() -> bytes:
    return _pdf([
        [
            "SampleCare Insurance Ltd",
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
        "SampleCare Insurance Ltd",
        "1. This document describes the general terms of the plan.",
        "2. Please read all sections carefully before making a claim.",
    ]])


async def _upload_run(client, headers, data, name="policy.pdf"):
    resp = await client.post(
        "/api/v1/documents/upload", headers=headers,
        files={"file": (name, data, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    document_id = resp.json()["document_id"]
    resp = await client.post(f"/api/v1/documents/{document_id}/analyse", headers=headers)
    assert resp.status_code == 202, resp.text
    analysis_id = None
    for _ in range(60):
        await asyncio.sleep(0.5)
        st = await client.get(f"/api/v1/documents/{document_id}/status", headers=headers)
        body = st.json()
        analysis_id = body.get("analysis_id") or analysis_id
        if body["document_status"] in ("completed", "review_required", "failed"):
            break
    assert analysis_id, "analysis_id never appeared in status payload"
    for _ in range(40):
        hs = await client.get(f"/api/v1/analyses/{analysis_id}/status", headers=headers)
        if hs.json()["hybrid_status"] in ("completed", "failed"):
            break
        await asyncio.sleep(0.5)
    return document_id, analysis_id


@pytest.mark.asyncio
async def test_hybrid_api_rich_policy(client):
    user = await register_user(client)
    headers = user["headers"]
    document_id, analysis_id = await _upload_run(client, headers, rich_policy())

    hs = await client.get(f"/api/v1/analyses/{analysis_id}/status", headers=headers)
    assert hs.status_code == 200, hs.text
    body = hs.json()
    assert body["hybrid_status"] == "completed", body
    assert body["findings_count"] >= 6
    assert body["rule_executions_count"] >= 17
    assert body["unsupported_count"] == 0

    summary = await client.get(f"/api/v1/analyses/{analysis_id}/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    sbody = summary.json()
    assert sbody["overview"]["insurer"] == "SampleCare Insurance Ltd"
    assert sbody["overview"]["sum_insured"] == "Rs.5,00,000"
    assert sbody["restrictions"], "expected restriction findings"

    findings = await client.get(f"/api/v1/analyses/{analysis_id}/findings?page_size=100", headers=headers)
    items = findings.json()["items"]
    by_cat = {}
    for f in items:
        by_cat.setdefault(f["category"], []).append(f)
    assert "waiting_period" in by_cat and "co_payment" in by_cat
    assert "deductible" in by_cat and "room_rent_limit" in by_cat and "exclusion" in by_cat
    wp_values = {f["extracted_value"] for f in by_cat["waiting_period"]}
    assert "30 days" in wp_values and "24 months" in wp_values
    # Every evidence-backed finding cites a real page + clause
    for f in items:
        if f["evidence_status"] == "explicitly_stated":
            assert f["page_number"] in (1, 2)
            assert f["clause_id"]
            assert f["supporting_excerpt"]
            assert f["supporting_excerpt"] in (f["original_clause_text"] or "")
    assert any(f["category"] == "co_payment" and f["extracted_value"] == "20%" for f in items)

    evidence = await client.get(f"/api/v1/analyses/{analysis_id}/evidence", headers=headers)
    assert evidence.status_code == 200 and evidence.json()["total"] >= 1

    # Without ground-truth labels we cannot claim precision/recall vs a human
    # gold set; instead assert the deterministic expectations above. Metrics
    # are computed in docs/hybrid-engine-evaluation.md from these fixtures.

    # Re-run hybrid analysis explicitly (idempotent)
    resp = await client.post(f"/api/v1/documents/{document_id}/run-analysis", headers=headers)
    assert resp.status_code == 202, resp.text
    for _ in range(40):
        hs = await client.get(f"/api/v1/analyses/{analysis_id}/status", headers=headers)
        if hs.json()["hybrid_status"] == "completed":
            break
        await asyncio.sleep(0.5)
    assert hs.json()["hybrid_status"] == "completed"
    assert hs.json()["findings_count"] == body["findings_count"]


@pytest.mark.asyncio
async def test_hybrid_api_conflicts_detected(client):
    user = await register_user(client)
    headers = user["headers"]
    _, analysis_id = await _upload_run(client, headers, conflict_policy())
    resp = await client.get(f"/api/v1/analyses/{analysis_id}/conflicts", headers=headers)
    assert resp.status_code == 200, resp.text
    types = {c["conflict_type"] for c in resp.json()["items"]}
    assert "waiting_period_values_differ" in types
    assert "coverage_vs_exclusion_same_condition" in types
    for c in resp.json()["items"]:
        assert c["requires_review"] is True
        assert c["resolution_status"] == "open"
        assert c["related_evidence"]


@pytest.mark.asyncio
async def test_hybrid_api_thin_policy_missing_info(client):
    user = await register_user(client)
    headers = user["headers"]
    _, analysis_id = await _upload_run(client, headers, thin_policy())
    findings = await client.get(
        f"/api/v1/analyses/{analysis_id}/findings?category=missing_information&page_size=100",
        headers=headers,
    )
    items = findings.json()["items"]
    assert items, "expected missing-information findings"
    for f in items:
        assert f["evidence_status"] == "not_found"
        assert f["extracted_value"] is None
        assert f["validation_status"] == "requires_human_review"
        s = f["summary"].lower()
        assert "could not be located" in s or "could be located" in s or "not located" in s


@pytest.mark.asyncio
async def test_hybrid_ownership_isolation(client):
    owner = await register_user(client)
    document_id, analysis_id = await _upload_run(client, owner["headers"], rich_policy())
    intruder = await register_user(client)
    for path in (
        f"/api/v1/analyses/{analysis_id}/status",
        f"/api/v1/analyses/{analysis_id}/summary",
        f"/api/v1/analyses/{analysis_id}/findings",
        f"/api/v1/analyses/{analysis_id}/evidence",
        f"/api/v1/analyses/{analysis_id}/conflicts",
    ):
        resp = await client.get(path, headers=intruder["headers"])
        assert resp.status_code == 404, (path, resp.text)
    resp = await client.post(
        f"/api/v1/documents/{document_id}/run-analysis", headers=intruder["headers"]
    )
    assert resp.status_code == 404, resp.text
