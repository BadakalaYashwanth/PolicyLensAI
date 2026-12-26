"""Step 8 evaluation harness: measures retrieval/citation/groundedness/
numeric/latency metrics over scripted scenarios against the live API.
Prints JSON metrics; numbers are reported verbatim in the evaluation doc.
"""

import asyncio
import json
import re
import time

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
NUM_RE = re.compile(r"\d{1,3}(?:,\d{2,3})*(?:\.\d+)?\s*(?:%|days?|months?|years?|hours?)?", re.I)


def numbers(text):
    return {re.sub(r"\s+", "", m.group(0).lower()) for m in NUM_RE.finditer(text or "")}


async def upload(client, h, path):
    data = open(path, "rb").read()
    r = await client.post("/documents/upload", headers=h, files={"file": ("p.pdf", data, "application/pdf")})
    doc_id = r.json()["document_id"]
    await client.post(f"/documents/{doc_id}/analyse", headers=h)
    aid = None
    for _ in range(90):
        await asyncio.sleep(1)
        b = (await client.get(f"/documents/{doc_id}/status", headers=h)).json()
        aid = b.get("analysis_id") or aid
        if b["document_status"] in ("completed", "review_required", "failed"):
            break
    for _ in range(60):
        hs = (await client.get(f"/analyses/{aid}/status", headers=h)).json()
        if hs["hybrid_status"] == "completed":
            break
        await asyncio.sleep(1)
    return doc_id


async def main():
    results = {"scenarios": [], "latencies_ms": []}
    async with httpx.AsyncClient(base_url=BASE, timeout=90) as c:
        r = await c.post("/auth/register", json={"email": f"eval{int(time.time())}@example.com", "password": "Password123!"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        doc = await upload(c, h, "/tmp/pltest/step8-policy.pdf")
        conv = (await c.post("/assistant/conversations", headers=h, json={"document_id": doc})).json()
        cid = conv["id"]

        # (id, question, expected_numeric, relevant_keywords, expect_status)
        cases = [
            ("explicit_waiting", "What is the waiting period?", ["30 days", "24 months"], ["waiting"], "explicitly_stated"),
            ("exclusion", "What is excluded under this policy?", [], ["cosmetic", "excluded"], None),
            ("copayment", "What is the co-payment percentage?", ["20%"], ["co-payment"], "explicitly_stated"),
            ("deductible", "What is the deductible amount?", ["Rs.5,000"], ["deductible"], "explicitly_stated"),
            ("room_rent", "Are there room rent restrictions?", ["Rs.3,000"], ["room rent"], "explicitly_stated"),
            ("sum_insured", "What is the sum insured?", ["Rs.5,00,000"], [], "explicitly_stated"),
            ("claim", "What must I do before filing a claim?", ["24 hours"], ["claim", "intimate"], None),
            ("missing_info", "Does this policy cover dental implantation?", [], [], "not_found"),
            ("unrelated", "What is the capital of France?", [], [], "not_found"),
        ]
        numeric_total = numeric_correct = 0
        precisions, recalls = [], []
        ev_items = ev_relevant = 0
        grounded = 0
        unsupported = 0
        schema_ok = 0
        total = 0

        for sid, q, expected_nums, keywords, expect_status in cases:
            t0 = time.monotonic()
            resp = await c.post(f"/assistant/conversations/{cid}/messages", headers=h, json={"content": q})
            dt = (time.monotonic() - t0) * 1000
            results["latencies_ms"].append(round(dt, 1))
            a = resp.json()["assistant_message"]
            total += 1
            ok_fields = all(k in a for k in ("id", "content", "evidence_status", "evidence", "follow_up_suggestions"))
            schema_ok += 1 if (resp.status_code == 200 and ok_fields) else 0

            ev_texts = [(e.get("excerpt") or "") for e in a["evidence"]]
            # Citation valid = excerpt present AND (page set, or field-based
            # evidence without a clause_id — the schedule-field path).
            citations_valid = all(
                t.strip() and (e.get("page_number") is not None or not e.get("clause_id"))
                for t, e in zip(ev_texts, a["evidence"])
            )
            # groundedness: answer numbers subset of evidence numbers (+1 for clause numbers)
            allowed = numbers(" ".join(ev_texts)) | {"1"}
            produced = numbers(a["content"] + " " + (a["explanation"] or ""))
            is_grounded = produced <= allowed
            grounded += 1 if is_grounded else 0
            if a["evidence_status"] == "explicitly_stated" and not a["evidence"]:
                unsupported += 1
            # exact numeric accuracy against user-visible text (content+explanation)
            visible = a["content"] + " " + (a["explanation"] or "")
            for en in expected_nums:
                numeric_total += 1
                if en.lower() in visible.lower():
                    numeric_correct += 1
            # retrieval precision/recall vs keyword relevance
            if keywords:
                rel = [any(k in t.lower() for k in keywords) for t in ev_texts]
                ev_items += len(rel)
                ev_relevant += sum(rel)
                precisions.append(sum(rel) / len(rel) if rel else 0.0)
                recalls.append(1.0 if any(rel) else 0.0)
            results["scenarios"].append({
                "id": sid, "status": a["evidence_status"], "expect_status": expect_status,
                "status_match": (expect_status is None or a["evidence_status"] == expect_status),
                "evidence": len(a["evidence"]), "citations_valid": citations_valid,
                "grounded": is_grounded,
                "expected_numbers_present": {en: (en.lower() in visible.lower()) for en in expected_nums},
            })
            print(f"{sid}: status={a['evidence_status']} ev={len(a['evidence'])} grounded={is_grounded} cit={citations_valid} lat={dt:.0f}ms nums={ {en: (en.lower() in visible.lower()) for en in expected_nums} }")

        # follow-up scenario (context)
        a = (await c.post(f"/assistant/conversations/{cid}/messages", headers=h, json={"content": "What is the waiting period?"})).json()["assistant_message"]
        total += 0  # warm-up for follow-up context
        r2 = await c.post(f"/assistant/conversations/{cid}/messages", headers=h, json={"content": "How long is that?"})
        a2 = r2.json()["assistant_message"]
        followup_ok = "waiting period" in a2["content"].lower() and "30 days" in a2["content"]
        schema_ok += 1 if r2.status_code == 200 else 0
        total += 1
        results["scenarios"].append({"id": "follow_up_context", "ok": followup_ok, "status": a2["evidence_status"]})
        print(f"follow_up_context: ok={followup_ok}")

        lat = sorted(results["latencies_ms"])
        results["metrics"] = {
            "n_answers": total,
            "schema_validation_success": round(schema_ok / max(total, 1), 4),
            "retrieval_precision_at5": round(sum(precisions) / max(len(precisions), 1), 4),
            "retrieval_recall_at5": round(sum(recalls) / max(len(recalls), 1), 4),
            "citation_validity": round(
                sum(1 for s in results["scenarios"] if s.get("citations_valid"))
                / max(sum(1 for s in results["scenarios"] if "citations_valid" in s), 1), 4),
            "groundedness": round(grounded / max(total - 1, 1), 4),
            "unsupported_claim_rate": round(unsupported / max(total, 1), 4),
            "exact_numerical_accuracy": round(numeric_correct / max(numeric_total, 1), 4),
            "exact_numerical": f"{numeric_correct}/{numeric_total}",
            "follow_up_context_ok": bool(followup_ok),
            "latency_ms_mean": round(sum(lat) / max(len(lat), 1), 1),
            "latency_ms_p95": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 1) if lat else None,
        }
        print("\nMETRICS:", json.dumps(results["metrics"], indent=2))


asyncio.run(main())
