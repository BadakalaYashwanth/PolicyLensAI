# PolicyLens AI — Production Deployment Architecture (Step 16 §2)

Status: **designed, not yet provisioned.** No services were purchased or
created in Step 16. Costs below are planning estimates to re-check at
signup time; nothing in this document is a created resource or a live URL.

## 1. Target architecture

```
Browser / MCP client
        │
        ▼
┌──────────────────────────────┐      ┌───────────────────────────────┐
│ Vercel (frontend)            │      │ Backend host: Render/Railway/ │
│ Next.js 14 app (frontend/)   │─────▶│ Fly — long-running uvicorn    │
│ NEXT_PUBLIC_API_BASE_URL=    │ API  │  • FastAPI REST  (:8000)      │
│   /api/v1 (same-origin       │ base │  • MCP streamable HTTP (:8001)│
│   rewrite proxy)             │ URL  │  • in-process jobs (single    │
│ BACKEND_INTERNAL_URL=        │      │    instance; see §4)          │
│   https://api.<domain>       │      │  • ML artifact + fonts on disk│
└──────────────────────────────┘      └───────┬───────────────┬───────┘
                                              │               │
                       PostgreSQL (asyncpg)   │               │ private files
                       via Supabase pooler    ▼               ▼
                                   ┌──────────────────┐  ┌────────────────────┐
                                   │ Supabase project │  │ Persistent disk /  │
                                   │ policylens-prod  │  │ private object     │
                                   │ (ap-south-1)     │  │ storage (target)   │
                                   └──────────────────┘  └────────────────────┘
        ▲
        │ JWT (same secret as API)        Resend / Meta webhooks ──▶ API/MCP hosts
        └──────────────────────────────────────────────────────────────
```

Why split frontend/backend hosts: the backend runs multi-minute PDF jobs,
loads a scikit-learn artifact, renders PDFs with WeasyPrint, and serves a
stateful-streamable MCP endpoint. Serverless functions (Vercel) time out
and cannot hold these reliably; a long-running container host is required.
Vercel is still the right home for the Next.js frontend.

## 2. Component choices

| Component | Choice | Why / trade-offs |
|---|---|---|
| Frontend host | **Vercel** (team `team_7zDWHRBoGDNmHtnDMPQWxlWN` already connected) | Native Next.js; root directory `frontend/`; instant rollbacks; free Hobby tier exists but is non-commercial — portfolio/demo use is fine, commercial launch needs Pro. Requires a **git repository** (none exists yet — see §6) or a files-upload deployment. |
| Backend (API + MCP) | **Render** (primary recommendation) or Railway/Fly.io | Long-running Python container; Web Services on Render/Railway/Fly all fit. Render Standard (2 GB RAM) recommended: Step 15 measured ~383 MB RSS for the API under processing load, plus WeasyPrint spikes; 512 MB tiers risk OOM during 30-page analyses. MCP runs as a second web service or same-process? — run as **separate service** (`python -m mcp_server.server`, :8001) sharing env vars and the persistent disk/DB. |
| Database | **Supabase PostgreSQL 15**, project `policylens-prod`, region **ap-south-1 (Mumbai)** | Org `yqabvvzzkeaybwpotoyl` already connected (2 unrelated INACTIVE projects — do not reuse). App already targets `postgresql+asyncpg` with Alembic (`database_url` from env). Use the **transaction pooler** (port 6543) + `prepared_statement_cache_size=0` for asyncpg compatibility. Free tier: 500 MB DB, project **pauses after ~1 week of inactivity** — acceptable for demo, not for a real launch (Pro removes pause + enables PITR). |
| Vector store | **None needed today** | Step 8 retrieval is document-scoped TF-IDF computed from extracted clauses (persisted in PostgreSQL), not an external vector DB. Adding pgvector/Qdrant is a future optimisation, deliberately not introduced now. |
| File storage | Persistent disk on the backend host **now**; private S3-compatible object storage **target** | Current `storage_service.py` writes to `STORAGE_ROOT` (local FS). Hosts with ephemeral disks would lose uploads on redeploy → either attach a persistent disk (Render persistent disk / Fly volume) or migrate the 4 storage functions to S3/Supabase Storage/R2 with signed URLs. Design + swap point: `file-storage-security.md`. |
| Workers/jobs | In-process (current), **with documented swap point** | `BackgroundTasks` + `asyncio.create_task` (LangGraph runner, report generation). Single-instance only. Before horizontal scale-out, move to Celery/RQ + Redis; the enqueue/execute boundary is `app/services/job_service.py`. Free tiers that sleep (Render free) break job latency expectations — paid always-on instance required for real use. |
| Monitoring/logs | Platform logs + health endpoints now; Sentry recommended | `GET /api/v1/health` (API); MCP behind auth middleware (401-logged). No error-tracking SDK is integrated today (`monitoring-and-recovery.md`). |
| Email | Resend (already integrated) | Needs `RESEND_API_KEY` + verified sending domain for `EMAIL_FROM`. |
| WhatsApp | Meta Cloud API (already integrated) | Needs app + phone-number ID + template approval for outside-24h sends. Official API only. |

## 3. Sizing notes (measured, Step 15 sandbox)

- API RSS ≈ 383 MB baseline under a 30-page processing burst (2 GB sandbox).
- 10 MB upload cap (`MAX_UPLOAD_MB`), 300-page cap, 300 s processing timeout.
- Report render ≈ 0.6–1.3 s/paper in sandbox probes.
- Conclusion: **2 GB RAM backend instance** is the safe floor; 1 GB is a
  risky squeeze with WeasyPrint + ML resident together.

## 4. Job execution model and its limits (honest)

Jobs run in the API process. Consequences: one instance only; deploys
interrupt in-flight jobs (rows remain `queued`/`processing` and can be
re-run); a crashed worker process loses the in-memory task. This matches
the current single-instance deployment and is acceptable for launch/demo,
with the queue migration noted as the scale-out path. Long tasks never
block request handling (they run as background tasks, and the API stays
responsive — verified live in Step 16).

## 5. Cost planning estimates (re-check at signup; €/$ as listed — nothing purchased)

| Item | Free/demo | Real launch | Notes |
|---|---|---|---|
| Vercel frontend | Hobby $0 (non-commercial) | Pro ≈ $20/mo | Hobby prohibits commercial use. |
| Backend host | — (free tiers sleep / 512 MB: unsuitable) | Render Standard ≈ $25/mo, or Railway/Fly usage-based ≈ $10–30/mo | Always-on ≥2 GB container + persistent disk. |
| Supabase PG | Free (500 MB, pauses when idle) | Pro ≈ $25/mo | Pro: no pause, daily backups + PITR options. |
| Object storage (future) | R2/Supabase free tiers exist | ~$0–5/mo at portfolio scale | Only when migrating off local disk. |
| Resend | Free tier (limited sends) | Usage-based | Needs verified domain. |
| Meta WhatsApp | Sandbox test number free | Per-conversation pricing by Meta | Needs business verification for production. |

## 6. Exact provisioning steps (manual actions — await user approval; no costs incurred yet)

1. **Git repository (prerequisite for Vercel git deploys).** Initialise git
   in `/home/user`, add `.gitignore` (exclude `.env`, `dev.db`, `storage/`,
   `.venv/`, `node_modules/`, `.next/`), push to GitHub under
   `BadakalaYashwanth` (account already linked to Vercel). *Not done in
   Step 16: creating/pushing a public repo is an external mutation needing
   explicit go-ahead.*
2. **Supabase:** create project `policylens-prod` (free plan, ap-south-1,
   org `yqabvvzzkeaybwpotoyl`) via dashboard or the connector's
   `create_project`; then run Alembic (`alembic upgrade head`) against the
   pooler URL; verify with the API health + register/upload smoke.
   *Connector can do this in one approved action; DB password must be set
   by the user/secret manager, not invented here.*
3. **Backend host:** create API service (build `./backend`, start
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, ≥2 GB, persistent
   disk mounted at the storage path or `STORAGE_ROOT` on the disk) and MCP
   service (`python -m mcp_server.server`, same env). Set env vars per
   `production-environment-setup.md`.
4. **Vercel:** create project `policylens` (root `frontend/`, framework
   Next.js), env: `NEXT_PUBLIC_API_BASE_URL=/api/v1`,
   `BACKEND_INTERNAL_URL=https://<api-host>`. Deploy; verify §13 flows.
5. **Domain (optional, paid — approval required):** attach custom domain,
   DNS per provider docs, HTTPS is automatic on Vercel/Render/Railway/Fly.
6. **Webhooks:** point Resend webhook + Meta webhook URLs at the API host
   routes with their secrets set as env vars (see
   `production-environment-setup.md`).

## 7. What was NOT done in Step 16

No project created, nothing purchased, no domain attached, no code pushed,
no resource mutated through either connector (read-only inventory only).
