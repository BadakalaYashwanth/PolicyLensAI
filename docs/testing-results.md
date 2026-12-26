# Testing Results — PolicyLens AI (Step 3)

Date: 2026-12-25 · Environment: sandbox (Python 3.13 venv, SQLite test/dev DBs;
PostgreSQL server unavailable — see `security-review.md`). All test documents fictional.

## Backend automated tests — `backend/tests/` (pytest)
**21 passed** (`test_api.py` 19 + `test_database.py` 2):

| Area | Cases |
|---|---|
| Health/auth | health 200; register→login→me; duplicate email 409; wrong password generic 401; unauthenticated 401 |
| Upload validation | valid PDF stored (generated key, 64-char hash, stored file exists); bad extension 422; bad MIME 422 `invalid_mime_type`; bad signature 422; empty 422; oversized (11 MB) 413; duplicate content 409; unsafe filename `../../evil.pdf` sanitised + contained; unauthenticated 401 |
| Retrieval/ownership | owner fetch 200 (no `storage_key` leaked); other user 404; missing id 404 |
| History API | pagination (2+1 of 3), status filter, filename search, invalid status 422 |
| Analysis workflow | analyse → 202 ids; polling to completed (doc/analysis/job); structured-empty result (`pipeline_pending`, no findings); ownership 404s; invalid analysis/job ids 404; `/analyses` history list |
| Report/ask foundations | generate 501 `report_not_ready` (owner) / 404 (other); missing report 404; ask 501 `assistant_not_ready` |
| Database | unique-email IntegrityError; owner relationship; status persistence analysis+job rows; overview keys present |

## Migration verification (Alembic, SQLite)
`upgrade head` → 6 tables + all indexes + FKs verified via PRAGMA ·
`downgrade base` → clean · re-`upgrade` → OK. (Two autogenerate defects —
missing GUID/Text imports — found, patched in the migration file, re-verified.)
⚠️ Live-PostgreSQL upgrade not yet run (no server in sandbox); identical
migration targets PG16 via docker-compose.

## Frontend integration E2E — `screenshots/run_step3_checks.py` (Playwright)
**16/16 passed** against the real backend through the Next.js proxy:
unauthenticated upload blocked with backend message · UI register → dashboard ·
"Signed in" sidebar · no sample banners in real mode · empty state for new user ·
real upload + 1.5s polling to completion · pipeline-pending honest analysis page ·
assistant 501 error state · real rows in My Policies & History · second-user
isolation (0 documents) · duplicate upload rejected with server message.
Screenshots: `screenshots/13-login-real.png` … `17-history-real.png`.

Fix found by E2E: a failed upload stranded users on the processing screen —
fixed (processing screen now appears only after upload succeeds; backend error
messages surface in the upload card), then re-verified 16/16.

## Frontend checks
`tsc --noEmit` ✅ · `next lint` ✅ · `next build` ✅ (routes incl. new `/login`).

## Regression
Step 2 mock mode remains available (unset `NEXT_PUBLIC_API_BASE_URL`) and all
Step 2 UI behaviour is preserved; backend pytest + Step 3 E2E run against the
real API. Nothing from Steps 1–2 was removed.
