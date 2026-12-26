# Backend Workflow — PolicyLens AI (Step 3)

## Inspection finding
No backend existed (workspace contained only `frontend/` + `docs/` from Steps 1–2).
Step 3 therefore built the backend from scratch in `backend/` following the Step 1
baseline and the structure suggested in the brief. Nothing existing was replaced;
the Step 2 frontend was extended (not rewritten) to call the real API.

## Stack
FastAPI 0.115 · Uvicorn · SQLAlchemy 2.0 async · Alembic · Pydantic v2 ·
PostgreSQL (asyncpg) in production · SQLite/aiosqlite **dev fallback only**
(no PostgreSQL server or Docker was available in the Step 3 sandbox — see
`security-review.md`). Auth: PBKDF2 password hashing + HS256 JWT (PyJWT).

## Structure
```
backend/
├── Dockerfile, requirements.txt, pytest.ini, alembic.ini, .env.example
├── alembic/            env.py (async) + versions/0d6c7fb8e285_initial_schema…
├── app/
│   ├── main.py         app factory, CORS, auth rate limiter, error handlers
│   ├── api/            router.py (/api/v1), deps.py (current user)
│   │   └── routes/     health, auth, documents, analyses, jobs, reports
│   ├── core/           config, security (hash+JWT), exceptions, logging
│   ├── database/       base, session, models/ (user, document, analysis,
│   │                   analysis_job, finding, report)
│   ├── schemas/        auth, document, analysis, job, report, common
│   └── services/       storage, document, analysis, job, report
└── tests/              test_api.py, test_database.py, conftest.py
```

## Request lifecycle (upload → workflow)
1. `POST /api/v1/documents/upload` (auth, multipart)
   → server-side validation (extension, MIME, `%PDF-` signature, emptiness,
     size ≤ `MAX_UPLOAD_MB`, duplicate-hash 409) — browser values never trusted.
   → bytes written to private storage under a generated key (`{uuid}.pdf`);
     metadata row created (`status=uploaded`). Original filename is display-only.
2. Frontend immediately calls `POST /api/v1/documents/{id}/analyse`
   → ownership + eligibility checks → creates `Analysis` + `AnalysisJob`,
     document → `queued`, returns 202 with ids.
3. Background task `process_analysis_job` (FastAPI BackgroundTasks):
   job/analysis/document → `processing` → `completed`
   (**workflow transitions only in Step 3** — no extraction/ML/RAG/LLM;
   analysis overview is structured-empty with `pipeline_pending=true`).
   Failures mark all three `failed` with a safe error code/message.
4. Frontend polls `GET /api/v1/documents/{id}/status` every 1.5s until
   `completed`/`failed`, then routes to `/analysis/{id}`, which renders the
   honest empty result (`Not found…` fields + pipeline-pending notice).

## Background job design / production note
In-process BackgroundTasks are sufficient for Step 3's transition-only worker.
Steps 4–9 add long-running extraction/ML/RAG/LLM stages: those **should move
to a durable queue/worker (Celery + Redis or RQ)** so jobs survive restarts,
retry safely, and scale. The swap point is `services/job_service.py`
(`queue` side = the analyse endpoint, `execute` side = `process_analysis_job`);
no API contracts need to change.

## Configuration
`backend/.env.example` — `DATABASE_URL`, `JWT_SECRET` (change outside dev!),
`ACCESS_TOKEN_EXPIRE_MINUTES`, `MAX_UPLOAD_MB` (must equal frontend
`NEXT_PUBLIC_MAX_UPLOAD_MB`), `STORAGE_ROOT`, `CORS_ORIGINS`, `AUTH_RATE_LIMIT`.

## Running locally
```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # adjust DATABASE_URL/JWT_SECRET
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
# or: docker compose up --build   (repo root: PostgreSQL 16 + backend)
```
Frontend in real mode: `NEXT_PUBLIC_API_BASE_URL=/api/v1` (Next dev server
proxies to `BACKEND_INTERNAL_URL`, default `http://localhost:8000`).
