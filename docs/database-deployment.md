# PolicyLens AI — Database Deployment (Step 16 §4)

## 1. Current state (verified)

- Models: SQLAlchemy 2.0 async (`backend/app/database/models/*` — users,
  documents, analyses, jobs, clauses/sections/fields/tables, ML results,
  findings/evidence, conversations/messages, agent runs/events, reports,
  email/WhatsApp deliveries/confirmations).
- Migrations: Alembic chain ending at `c9d0e1f2a3b4_step14_multilingual_language_columns`;
  full chain verified by upgrade/downgrade cycle on the dev SQLite DB (Step 14).
- Runtime: `get_db()` yields a request-scoped session and commits on exit;
  background jobs use fresh sessions. `expire_on_commit=False`.
- **Not yet verified:** PostgreSQL wire behaviour. No PostgreSQL server or
  Supabase PolicyLens project existed in the sandbox during Steps 3–16, so
  all execution evidence is SQLite (aiosqlite, WAL + busy_timeout).
  PostgreSQL is the configured production dialect (`postgresql+asyncpg`
  default in `config.py`; `is_postgres` flag exists) but is unproven until
  §3 is executed.

## 2. Production configuration (Supabase)

1. Create project `policylens-prod`, region `ap-south-1`, plan free
   (demo) → Pro for launch (see architecture doc for pause/backup limits).
2. Connection string: use the **transaction pooler** endpoint
   (`aws-0-<region>.pooler.supabase.com:6543`) and set
   `DATABASE_URL=postgresql+asyncpg://postgres.<ref>:<password>@…:6543/postgres?prepared_statement_cache_size=0`.
   (asyncpg + transaction pooling requires disabling the prepared-statement
   cache; session-pooler/direct URLs are alternatives if ever needed.)
3. Apply migrations from the backend service (one-off/release command):
   `alembic upgrade head` with `DATABASE_URL` set to the pooler URL.
   `alembic/env.py` reads `get_settings().database_url`, so no code change
   is needed.
4. Smoke-verify: API `/api/v1/health` 200, register/login, upload +
   analyse a fictional PDF end-to-end (the Step 16 live script, repointed).
5. Access restrictions: Supabase default restricts network exposure to the
   pooler; the `postgres` role password is the secret (platform secret
   manager). The app connects as a single role — row-level ownership is
   enforced in application code (owner-scoped queries), as verified in
   Steps 11/13/15. Do **not** expose the PostgREST/Data API to the public
   for this schema (the app's own JWT auth is the security boundary).

## 3. Migration safety rules

- **No destructive migrations in production without a verified backup and
  explicit approval** (standing Step 16 constraint). Alembic downgrades
  exist for the chain but downgrading a populated production DB is a
  manual, approved operation — prefer forward-fix migrations.
- Take/verify a backup (Supabase dashboard backup or `pg_dump` via the
  direct connection) immediately before `alembic upgrade head` on the
  first production apply; the schema starts empty, so risk is minimal at
  initial provisioning, then grows.
- Run migrations **before** deploying code that needs new columns
  (expand → migrate → deploy order).

## 4. Pooling, indexes, performance notes

- Pooling: Supabase transaction pooler in front of PostgreSQL; the app's
  SQLAlchemy pool (`pool_pre_ping=True`) is compatible. Keep pool sizes
  small on the app side — the pooler multiplexes.
- Indexes: models define PK/FK indexes plus the queried owner/status
  columns used by list/status endpoints (built across Steps 3–14
  migrations). No PostgreSQL `EXPLAIN` evidence exists yet — at first
  production provisioning, capture `EXPLAIN ANALYZE` for the document-list,
  status-poll, and findings queries and add indexes only on evidence.
- SQLite-only pragmas (WAL/busy_timeout) are applied conditionally on
  `database_url.startswith("sqlite")` and do not affect PostgreSQL.

## 5. Backup / restore

- Supabase free: daily backups with limited retention (confirm exact
  window in the dashboard at creation); Pro adds point-in-time recovery.
- Manual belt-and-braces: scheduled `pg_dump` (custom format) to private
  object storage from an admin workstation; test a restore into a scratch
  project before relying on it.
- Restore drills are a **manual action** at provisioning time (documented
  here, not executed in Step 16 because no production DB exists yet).

## 6. Verification status

| Item | Status |
|---|---|
| Alembic chain on SQLite | ✅ Verified (Steps 3–14, cycle-tested) |
| asyncpg dialect wiring | ⚠️ Implemented, **not wire-verified** (no PG available) |
| Supabase pooler + prepared statements | ⚠️ Designed (URL param above), not verified |
| Backup/restore | 📋 Runbook above; **not executed** (no prod DB yet) |
| Production data | None — no real customer data touched at any step |
