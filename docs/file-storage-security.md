# PolicyLens AI — File Storage & Security (Step 16 §5)

## 1. Current implementation (verified)

All file persistence goes through one module:
`backend/app/services/storage_service.py` (uploads + generated reports).

Current properties:

- **Private by construction:** files live under `STORAGE_ROOT`
  (default `./storage/private`), outside any web-served directory. There
  are no public URLs for uploaded PDFs or reports at any point.
- **Safe naming:** stored keys are generated server-side from
  document/report ids (`build_storage_key` / `report_storage_key`);
  user filenames are sanitised for display only
  (`safe_display_filename`) and are never used as paths. Path-traversal
  filenames were verified safe in Step 15 (`../../etc/passwd`-style names
  stored harmlessly).
- **Validation before storage:** upload pipeline checks emptiness, `.pdf`
  extension, MIME type, `%PDF-` magic bytes, and size (`MAX_UPLOAD_MB`,
  enforced with a bounded read of `max_upload_bytes + 1`). Encrypted PDFs
  are rejected with a typed error.
- **Ownership-checked access:** downloads/read paths resolve the DB row,
  verify `owner_id == current_user`, and only then touch the filesystem
  (`resolve_stored_path`); cross-user report/document access returns 404
  (verified in Step 15 IDOR sweeps and MCP ownership tests).
- **Deletion:** `delete_stored_file` removes the stored object when its
  owning record is deleted (document delete flow).
- Reports are derived artifacts: regenerable from the saved analysis
  snapshot, versioned per (document, type, language).

## 2. Production target design (object storage)

The local-filesystem backend is correct for single-instance deployments
**on persistent disks**, but is the wrong primitive for ephemeral hosts or
multi-instance scale-out. Target design when migrating (no code changed in
Step 16 — the swap is contained):

1. Replace the internals of `storage_service.py`'s four operations
   (`save_pdf`, `resolve_stored_path`, `save_report_pdf`,
   `delete_stored_file`) with S3-compatible calls (Supabase Storage, AWS
   S3, or Cloudflare R2). Callers (document/report services, MCP tools)
   keep the same signatures — the DB stores only the object key, exactly
   as today.
2. Bucket policy: **private bucket, no public access, no listing**.
   Access only via short-lived **presigned URLs** (≤ 5 min) minted after
   the same owner check the API performs today, or via server-side
   streaming. Never embed bucket credentials in the frontend.
3. Keys: `<owner_id>/<document_id>/<uuid>.pdf` style prefixes (defence in
   depth — ownership still enforced in app code, not by key secrecy).
4. Enable bucket access logging + versioning (soft-delete protection),
   SSE encryption at rest (provider default), and lifecycle rules aligned
   with the retention policy in `privacy-and-data-handling.md`
   (delete objects when their DB rows are deleted; orphan sweep job).
5. Validate type/size at the API edge as today (object storage trusts
   nothing the API didn't check).

Until that migration: the production host **must** provide a persistent
disk/volume mounted at `STORAGE_ROOT` (Render persistent disk / Fly
volume / Railway volume), otherwise deploys will silently lose uploads.
This is flagged High in `production-readiness-review.md` §4.

## 3. Retention & deletion

- Objects live as long as their owning document/report rows.
- Deletion paths today: document delete (removes stored PDF + report
  files), account-level deletion via operator request (documented in the
  Privacy page; in-app account deletion is not implemented).
- Future object-storage lifecycle: hard-delete on row deletion, plus a
  periodic orphan-key sweep comparing bucket listing to DB keys.

## 4. Status

| Item | Status |
|---|---|
| Private local storage, safe keys, owner checks, validation | ✅ Implemented + verified (Steps 4/10/15/16) |
| Persistent-disk production deployment | 📋 Provisioning requirement (architecture §6) |
| Object storage + presigned URLs | 📋 Designed above; **not implemented** (no bucket, no credentials) |
| Access logging / lifecycle automation | 📋 Target design; not implemented |
