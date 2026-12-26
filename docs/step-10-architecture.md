# Step 10 — Report Generation Architecture

## Principle

A report is a **rendering of saved analysis rows**, never a new analysis.
Generation reads only what previous steps persisted (extraction overview,
Step 7 presentation findings, Step 6 conflicts) and formats it. No LLM
calls, no re-extraction, no new findings — so a report is reproducible
from its bound analysis version and can never invent or contradict the
on-screen analysis.

## Components

```
POST /reports/generate ──► report_service.create_report (owner + readiness checks, version++)
        │
        └─► schedule_generation ──► run_generation (background task, own DB session)
                ├─► reporting.data.prepare_report_data  (read-only snapshot)
                ├─► reporting.pdf.render_report         (ReportLab Platypus)
                └─► storage_service.save_report_pdf     (private flat storage)
GET  /reports/{id}/download ──► owner check + status=ready ──► FileResponse (authenticated stream)
```

| File | Role |
|---|---|
| `backend/app/services/reporting/data.py` | Pure read layer: overview JSON + policy-number field, presentation findings grouped into pros/cons/questions/waiting/exclusions/conditions, deduped evidence (max 50, flagged when truncated), open-conflict count, section-name lookup via clause originals. Human-readable clause references only (UUID-like references are dropped). |
| `backend/app/services/reporting/pdf.py` | ReportLab renderer: cover template + body template, headers/footers, two-pass "Page X of Y" stamping (PyMuPDF), DejaVu Unicode fonts (₹-safe) with Helvetica fallback, splittable long excerpts. |
| `backend/app/services/report_service.py` | Lifecycle: create (versioning), background render, ready/failed transitions, failure cleanup, delete, stale detection helpers. Reuses Step 3 ownership helpers (`ensure_document_owned`, `get_owned_report`, `get_latest_report`). |
| `backend/app/api/routes/reports.py` | Spec-shaped REST surface (see `step-10-api.md`). |
| `backend/app/api/routes/documents.py` | Legacy `/{document_id}/report*` routes delegate to the same service. |
| `frontend/src/components/reports/ReportActions.tsx` | Generate (full/executive), real-status polling, history with stale badges, authenticated blob download, two-step delete; Email/WhatsApp remain previews. |

## Data flow guarantees

- **Readiness gate**: generation requires a completed extraction
  (`extraction_status == completed`). ML/hybrid enrichment is optional;
  their absence simply renders extraction-backed content. Unfinished or
  failed analyses are refused with 409 — never rendered as facts.
- **Missing values** stay `None` in `ReportData` and render as
  "Not found in uploaded document".
- **Evidence fidelity**: excerpts are the saved `supporting_excerpt`
  strings verbatim (only HTML-escaped for ReportLab markup; ₹ is
  transliterated only in the non-Unicode fallback).
- **Validation status** from Step 7 (`verified`, `partially_supported`,
  `requires_review`, `conflicting`, `unsupported`) is printed on every
  finding — never hidden.

## Versioning

Each generation creates a **new row** with `version = max+1` per
(analysis, report_type). Old versions are preserved and remain
downloadable. When a newer analysis exists for the document, older
reports are flagged `is_stale` in API responses and badged in the UI
("Based on older analysis"). Nothing is ever overwritten.

## Failure handling

Rendering runs in a background asyncio task with its own session.
On exception: status → `failed`, generic `error_message` stored, any
partial file deleted, exception logged with ids only (no policy text).
The API never exposes internal exception text.
