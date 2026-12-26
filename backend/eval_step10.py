"""Step 10 evaluation harness (measured, live server, fictional fixture).

Metrics: generation success rate, time-to-ready (mean/p95), section
completeness, evidence/page-ref presence, disclaimer presence,
download success, UUID-leak defects. Run with backend .venv python:
    .venv/bin/python eval_step10.py
"""

import asyncio
import re
import time
import uuid

import fitz
import httpx

BASE = "http://127.0.0.1:8000/api/v1"
FIXTURE = "/tmp/pltest/step8-policy.pdf"

FULL_SECTIONS = [
    "Insurance Policy Analysis Report", "Executive Summary", "Policy Overview",
    "Pros", "Cons and Restrictions", "Waiting Periods", "Exclusions",
    "Important Policy Conditions", "Questions to Ask", "Supporting Evidence",
    "Limitations and Disclaimer",
]
EXEC_REQUIRED = [
    "Executive Summary", "Policy Overview", "Pros",
    "Cons and Restrictions", "Questions to Ask", "Limitations and Disclaimer",
]
EXEC_FORBIDDEN = ["Supporting Evidence", "Important Policy Conditions"]


async def main() -> dict:
    async with httpx.AsyncClient(base_url=BASE, timeout=120) as c:
        email = f"eval10-{uuid.uuid4().hex[:8]}@example.com"
        r = await c.post("/auth/register", json={"email": email, "password": "eval-password-123"})
        r.raise_for_status()
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        with open(FIXTURE, "rb") as fh:
            up = await c.post("/documents/upload", headers=headers,
                              files={"file": ("step8-policy.pdf", fh, "application/pdf")})
        up.raise_for_status()
        document_id = up.json()["document_id"]
        r = await c.post(f"/documents/{document_id}/analyse", headers=headers)
        r.raise_for_status()
        for _ in range(240):
            st = (await c.get(f"/documents/{document_id}/status", headers=headers)).json()
            if st.get("status") in ("completed", "failed") or st.get("analysis_status") == "completed":
                break
            await asyncio.sleep(1.0)

        results = []
        for report_type in ("full", "full", "full", "full", "executive", "executive", "executive", "executive"):
            started = time.monotonic()
            gen = await c.post("/reports/generate", headers=headers,
                               json={"document_id": document_id, "report_type": report_type})
            rec = {"type": report_type, "http": gen.status_code}
            if gen.status_code == 202:
                rid = gen.json()["id"]
                done = None
                for _ in range(120):
                    cur = (await c.get(f"/reports/{rid}", headers=headers)).json()
                    if cur["status"] in ("ready", "failed"):
                        done = cur
                        break
                    await asyncio.sleep(0.5)
                rec["status"] = done["status"] if done else "timeout"
                rec["seconds"] = round(time.monotonic() - started, 2)
                if rec["status"] == "ready":
                    dl = await c.get(f"/reports/{rid}/download", headers=headers)
                    rec["download_http"] = dl.status_code
                    doc = fitz.open(stream=dl.content, filetype="pdf")
                    text = re.sub(r"\s+", " ", "".join(pg.get_text() for pg in doc))
                    rec["pages"] = doc.page_count
                    required = FULL_SECTIONS if report_type == "full" else EXEC_REQUIRED
                    rec["sections_present"] = sum(1 for s in required if s in text)
                    rec["sections_required"] = len(required)
                    rec["forbidden_present"] = [s for s in EXEC_FORBIDDEN if s in text] if report_type == "executive" else []
                    rec["has_page_refs"] = bool(re.search(r"Page [12]\b", text))
                    rec["has_disclaimer"] = "legally binding insurance advice" in text
                    rec["has_uuid_leak"] = bool(re.search(
                        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text))
                    rec["has_not_found_label"] = "Not found in uploaded document" in text
            results.append(rec)
            print(rec, flush=True)

        ready = [r for r in results if r.get("status") == "ready"]
        times = sorted(r["seconds"] for r in ready)
        summary = {
            "attempts": len(results),
            "successes": len(ready),
            "success_rate": len(ready) / len(results) if results else 0,
            "mean_seconds": round(sum(times) / len(times), 2) if times else None,
            "p95_seconds": times[min(len(times) - 1, int(0.95 * len(times)))] if times else None,
            "downloads_ok": sum(1 for r in ready if r.get("download_http") == 200),
            "section_completeness": [
                f"{r['sections_present']}/{r['sections_required']} ({r['type']})" for r in ready
            ],
            "evidence_refs_ok": all(r.get("has_page_refs") for r in ready),
            "disclaimer_ok": all(r.get("has_disclaimer") for r in ready),
            "uuid_leaks": sum(1 for r in ready if r.get("has_uuid_leak")),
            "exec_forbidden_sections": sum(len(r.get("forbidden_present", [])) for r in ready),
        }
        print("\nSUMMARY:", summary)
        return summary


if __name__ == "__main__":
    asyncio.run(main())
