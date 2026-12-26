# Step 10 — Storage & Security

## Private storage

Generated PDFs live in the existing private storage root
(`STORAGE_ROOT`, never web-served) under flat keys `report-{report_id}.pdf`
— flat because the Step 3 resolver (`resolve_stored_path`) accepts only
basename keys directly under the root, with traversal guards
(`storage_service.save_report_pdf`, `report_storage_key`).

Metadata lives in the `reports` table: `storage_key`, `file_size_bytes`,
`status`, `report_type`, `version`, `error_message`, timestamps.
Retention is explicit: a report (row + file) persists until its owner
deletes it; regeneration never overwrites, so storage grows by one
file per version by design.

## Access control

- Every endpoint resolves the caller via JWT and checks
  `report.owner_id == caller` (same pattern as documents/analyses).
  Foreign ids return 404 on get, download, delete and generate.
- Downloads are authenticated streams; there are **no permanent links,
  no public URLs, no signed-URL infrastructure**. The frontend fetches
  bytes with the Bearer token and downloads via a transient object URL.
- Generation refuses unfinished/failed analyses (409): unverified
  content is never rendered as fact.
- The policy number appears in a report only when it was extracted
  from the owner's own document, and only in that owner's PDF.

## Failure cleanup

If rendering or saving fails mid-flight, the partial file (if any) is
deleted, the row is marked `failed` with a generic message, and the
client sees only "Report generation failed. Please try again."

## Logging

Logs contain report/analysis ids, type, byte size and duration
(`report_ready report=… analysis=… type=… size=… duration_ms=…`).
Policy text, excerpts and file contents are never logged.

## Known limitations

- Background tasks are in-process asyncio tasks (same pattern as the
  Step 3–9 job runner): a server restart mid-generation leaves the row
  in `generating`/`pending`. No worker queue exists yet; reconciliation
  (Step 9's agent runner has one) is future work.
- Storage-root encryption/retention policies are deployment concerns
  (Step 16), not application features.
