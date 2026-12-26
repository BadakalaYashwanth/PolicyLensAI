# Security Review — PolicyLens AI (Step 3)

Scope: backend + frontend wiring built in Step 3. Development sandbox only —
**this application must not be used with real customer documents yet** (see gaps).

## Implemented & verified (tests in `backend/tests/` + browser E2E)
- **Authentication**: PBKDF2-HMAC-SHA256 password hashing (600k iterations,
  per-password salt, constant-time verify); HS256 JWT with expiry (60 min
  default); generic login failures (no account-existence leakage).
- **Authorization/ownership**: every document/analysis/job/report query is
  owner-scoped; accessing another user's resource returns **404** (existence
  not leaked). Verified at API level and via browser (second user sees 0 docs).
- **File upload validation** (server-side, browser never trusted): extension,
  declared MIME, actual `%PDF-` signature, empty-file and size-limit (413)
  checks; per-owner duplicate SHA-256 rejection (409).
- **Private storage**: generated `{uuid}.pdf` keys under a private root outside
  web directories; original filename sanitised to a display-only value
  (traversal-proof, verified with `../../evil.pdf`); `storage_key` and paths
  are never serialised into API responses.
- **Error hygiene**: uniform `{detail, code}` envelope with safe messages;
  internal exceptions logged server-side only; job failures expose only a
  safe code/message.
- **Rate limiting**: in-memory per-IP limiter on `/auth/*` (default 30/min,
  env-tunable) returning 429.
- **CORS**: explicit origin allowlist from configuration (no wildcard).
- **Secrets**: env-driven (`JWT_SECRET`, `DATABASE_URL`); `.env` git-ignored;
  no credentials in logs (logs contain ids/sizes/statuses only, never file
  content, passwords, or tokens).
- **Pydantic validation** on all inputs (pagination bounds, enums, email format,
  password length).

## Known limitations / blockers before real customer data
1. **No live PostgreSQL verification yet**: this sandbox has only the PG client
   (no server/Docker). Production path is `docker-compose.yml` (PG16 + asyncpg);
   the identical Alembic migration was verified on SQLite. Run
   `docker compose up` and re-verify upgrade on PG before production.
2. **Dev defaults must change**: `JWT_SECRET=dev-only-change-me` and the compose
   Postgres password are placeholders. Use a secret manager; rotate on deploy.
3. **Rate limiter is in-memory/per-process** — enforce at the gateway/reverse
   proxy (and per-account lockout/backoff) in production.
4. **No DELETE document endpoint yet** (soft-delete column exists): the UI
   surfaces an honest "not available on the server yet" error. Add with
   ownership-checked hard/soft delete + storage cleanup in a later step.
5. **No transport/TLS, backup, or audit-log retention** in this step — handled
   at deployment (Step 16) and ops setup.
6. **BackgroundTasks are in-process**: adequate for the Step 3 transition-only
   worker; move to Celery/Redis (or equivalent) before long-running Steps 4–9
   processing (documented in `backend-workflow.md`).

## Verdict
Suitable for continued development with fictional documents. Not yet suitable
for real customer policy documents until items 1–3 are addressed at deployment.
