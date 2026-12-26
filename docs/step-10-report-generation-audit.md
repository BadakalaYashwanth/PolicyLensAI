# Step 10 — Report Generation Audit

## 1. Existing implementation (verified in code)

| Piece | State |
|---|---|
| PDF libraries | **PyMuPDF 2.3** installed (Step 4 extraction). ReportLab absent → installed (`reportlab 5.2.0`) for Platypus layout |
| `Report` model | Foundation only (Step 3): id, document_id, analysis_id?, owner_id, status enum (pending/generating/ready/failed), language, storage_key, timestamps. **Missing**: report_type, version, error_message, file_size |
| `report_service` | Ownership helpers + `get_latest_report` + 501 stub (`generation_not_ready`) |
| Routes | `GET /reports/{id}` (real), `POST /reports/{id}/generate` (501), `GET /reports/{id}/download` (501); legacy `POST /documents/{id}/report/generate` + `GET /documents/{id}/report` (501/404 stubs) |
| Schemas | `ReportPublic` (basic), `ReportGenerateRequest {language, variant}` exists for the legacy route |
| Storage | `storage_service`: flat private storage root, `save_pdf` (sha256), `resolve_stored_path` (basename-only, traversal-guarded), `delete_stored_file`. Uploads stored flat as `{document_id}.pdf` |
| Analysis data | `analysis.overview` JSON (Step 4 fields), Step 7 presentation rows (`analysis_findings` kind pro/con/question + extra priority/validation), Step 6 `insurance_findings`/`analysis_conflicts`, evidence via `supporting_excerpt`/`page_number`/`clause_reference` |
| LangGraph outputs (Step 9) | `agent_runs` records orchestration only; reports must read **saved analysis results**, not graph state |
| Frontend | `ReportActions` (Download disabled + honest notice, Email/WhatsApp previews), `api.getReportDownloadUrl` → legacy `/documents/{id}/report`; mock "preparing" stage |

## 2. Missing functionality

1. PDF rendering service (11-section report, cover, headers/footers,
   page numbers, tables, wrapping, multi-page).
2. Report data-preparation layer reading **saved** analysis rows only
   (no re-analysis, no LLM calls during rendering).
3. Real generate/list/get/download/delete endpoints + regeneration
   versioning; legacy stubs replaced with working behaviour.
4. Model columns: `report_type`, `version`, `error_message`,
   `file_size_bytes` (one additive migration).
5. Storage helpers for report files (flat-name convention compatible
   with existing `resolve_stored_path`), failure cleanup.
6. Frontend wiring: generate (full/executive), status polling, download
   (authenticated blob fetch), history with stale-version flag, delete.

## 3. Recommended architecture

- New package `app/services/reporting/`: `data.py` (pure read/compare of
  saved rows → `ReportData` dataclass) + `pdf.py` (ReportLab Platypus
  rendering). `report_service.py` rewritten to own lifecycle
  (create → background generate → ready/failed → delete) reusing
  existing ownership helpers.
- Endpoints under `/reports` (spec-shaped): `POST /generate`,
  `GET /` (list), `GET /{id}`, `GET /{id}/download`,
  `DELETE /{id}`; legacy `/documents/{id}/report*` delegate to the same
  service for compatibility.
- Fonts: DejaVu (system) registered with ReportLab for full Unicode
  (₹ in amounts); fallback chain documented in
  `step-10-storage-security.md`.

## 4. Database changes

One additive migration on `reports`: `report_type` (default `full`),
`version` (default 1), `error_message` (nullable), `file_size_bytes`
(nullable). No new tables; `status` enum unchanged.

## 5. Storage strategy

Generated PDFs stored flat in the existing private storage root as
`report-{report_id}.pdf` (compatible with the basename-only resolver).
Downloads are authenticated streams (`FileResponse`) after owner +
`ready` checks — no permanent/public URLs, no signed-URL infrastructure
exists to reuse. Failed generations delete partial files; deletion
removes row + file. Retention: reports persist until user deletes them;
regeneration creates a new versioned row (never overwrites).

## 6. Security considerations

- Owner checks on every endpoint (404 for others, never 403).
- Report content derives only from the owner's own saved analysis;
  generation refuses (409) unless extraction/hybrid completed —
  unverified or missing analyses never render as facts.
- Missing values render as "Not found in uploaded document"; policy
  number included only when extracted, for the owning user only.
- Logs record report/user/document ids + status + duration — never
  policy text. PDF bytes served only to the authenticated owner.
