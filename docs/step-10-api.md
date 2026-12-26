# Step 10 — Report API

All endpoints require a Bearer token and are owner-scoped: another
user's resources always return **404** (existence is never leaked).

## Endpoints

| Method & path | Behaviour |
|---|---|
| `POST /api/v1/reports/generate` | Body `{document_id, analysis_id?, report_type: full\|executive, format: pdf, language: en}`. Creates a new versioned report (`pending`), schedules background rendering, returns **202** with the report. **409** when the analysis is missing/unfinished/failed. **404** for foreign documents/analyses. |
| `GET /api/v1/reports?document_id=` | Lists the caller's reports (newest first), optionally filtered by document. Each entry carries `version`, `report_type`, `status`, `download_available`, `is_stale`. |
| `GET /api/v1/reports/{report_id}` | One report, incl. `error_message` when failed and `is_stale` when a newer analysis exists. |
| `GET /api/v1/reports/{report_id}/download` | Owner-only authenticated PDF stream (`FileResponse`, `application/pdf`). **409** while not ready. No public or signed URLs exist. |
| `DELETE /api/v1/reports/{report_id}` | Deletes the row and its private file. **204**. |
| `POST /api/v1/documents/{id}/report/generate` | Legacy alias (Step 3 surface): latest completed analysis, full report, same service. Accepts the old `{language, variant}` payload (ignored). |
| `GET /api/v1/documents/{id}/report` | Legacy alias: latest report for the document (**404** when none). |

## Report object (`ReportPublic`)

```json
{
  "id": "…", "document_id": "…", "analysis_id": "…", "owner_id": "…",
  "status": "pending|generating|ready|failed",
  "report_type": "full|executive", "version": 1, "language": "en",
  "error_message": null, "file_size_bytes": null,
  "download_available": false, "is_stale": false,
  "created_at": "…", "updated_at": "…"
}
```

Errors use the standard envelope `{"detail": …, "code": …}` with codes
`no_analysis`, `analysis_not_ready`, `report_not_ready`, `not_found`.

## Frontend mapping (`frontend/src/lib/api.ts`)

`generateReport`, `listReports`, `getReport`, `downloadReport`
(authenticated blob fetch → object URL → anchor click; the URL is
revoked immediately and never leaves the browser), `deleteReport`.
The mock client reports demo mode honestly instead of fabricating PDFs.
