# PolicyLens AI

**AI-powered insurance policy analysis** — upload a policy PDF and see its benefits,
limitations, exclusions, waiting periods, and the questions to ask your insurer, in
simple language and up to 10 languages. Every finding carries page-level evidence from
your own document; when the document doesn't contain an answer, the system says so
instead of inventing one.

> **Live demo:** not yet publicly deployed. The application is verified end-to-end in
> production mode locally (Step 16: production build + live API/MCP checks, 14/14).
> Public hosting on Vercel + a long-running backend host + Supabase PostgreSQL is
> designed and documented (`docs/production-deployment-architecture.md`) and awaits
> account provisioning — no live URL is claimed until it is verified.

---

## 1. What it does

PolicyLens ingests a health-insurance policy PDF, extracts and segments its text,
classifies every clause with a machine-learning model, applies a deterministic
insurance rule engine, and presents an evidence-backed dashboard: **Pros, Cons,
Questions to Ask**, policy overview, and expandable clause evidence. A grounded
assistant answers follow-up questions strictly from the document, LangGraph agents
can run the whole workflow as checkpointed jobs, results can be rendered as a
branded PDF report (English + 9 Indic languages), delivered by email (Resend) or
WhatsApp (Meta Cloud API) only after explicit in-app confirmation, and the whole
capability surface is exposed to AI clients through an authenticated MCP server.

## 2. Key features

- PDF upload with server-side validation (type, magic bytes, size, page limits),
  text extraction (PyMuPDF; OCR-ready path), section/clause segmentation
- ML clause classification (14 labels) + entity extraction (money, %, periods…)
- 17-rule hybrid insurance engine with conflict detection — rules never emit
  numbers without evidence
- Pros / Cons / Questions-to-Ask presentation layer with per-finding evidence
  (page + excerpt + clause reference) and validation status
- Evidence-grounded RAG assistant (TF-IDF retrieval over your document's clauses;
  deterministic templates by default, optional guarded LLM explainer)
- LangGraph-orchestrated agent runs (new analysis, coverage questions, report
  generation, email-preview intents) with checkpoints and resumability
- PDF reports: ReportLab for English, WeasyPrint + bundled Noto fonts for Indic
  scripts (correct complex-text shaping), versioned, owner-only downloads
- Email (Resend) & WhatsApp (Meta) delivery: **preview → confirm → send** only,
  single-use expiring confirmations, idempotency keys, signed webhooks
- MCP server (Streamable HTTP, JWT-authenticated): 8 owner-scoped tools
- 10 languages end-to-end: UI, analysis, assistant, reports, delivery previews
  (EN, Telugu, Hindi, Tamil, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi)
- Security-first defaults: PBKDF2 password hashing, JWT auth, per-route ownership
  checks, production secret guardrails, rate limits, audit logging without secrets/PII

## 3. Architecture

```mermaid
flowchart TB
    Browser["Browser (Next.js UI)<br/>dashboard · analysis · assistant · reports"]
    MCPClient["MCP clients<br/>(AI assistants / tooling)"]

    subgraph FE["Frontend — Vercel (production target)"]
        Next["Next.js 14 app<br/>/api/v1 rewrite proxy"]
    end

    subgraph BE["Backend — long-running host (Render/Railway/Fly)"]
        API["FastAPI REST API<br/>auth · upload · jobs · analysis · reports"]
        Agent["LangGraph agent runner<br/>checkpointed runs"]
        MCP["MCP server :8001<br/>8 tools · JWT auth"]
        Jobs["Background jobs<br/>extraction → ML → hybrid → presentation"]
    end

    subgraph AI["AI layer (in-process)"]
        ML["TF-IDF + Logistic Regression<br/>clause labels + entities"]
        Rules["17-rule insurance engine<br/>+ conflict detection"]
        RAG["Document-scoped TF-IDF RAG<br/>grounded assistant"]
    end

    DB[("PostgreSQL (Supabase)<br/>users · documents · analyses<br/>findings · reports · deliveries")]
    FS[("Private storage<br/>uploads & report PDFs")]
    Prov["Resend (email)<br/>Meta Cloud API (WhatsApp)"]

    Browser --> Next --> API
    MCPClient --> MCP
    API --> Jobs --> AI
    Agent --> Jobs
    API --> DB
    Jobs --> DB
    API --> FS
    MCP --> API
    API --> Prov
```

Design notes: the frontend talks only to its own origin (`NEXT_PUBLIC_API_BASE_URL=/api/v1`);
the Next.js server rewrites to the API host, so no backend secret ever reaches the browser.
The MCP server reuses the same services, DB sessions, and JWTs as REST — no business logic
is duplicated. Full rationale: `docs/production-deployment-architecture.md`.

## 4. Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14 (App Router), TypeScript, custom CSS design system |
| Backend | FastAPI 0.168, SQLAlchemy 2.0 async, Alembic, Pydantic v2 |
| Database | PostgreSQL 15 (Supabase, pooler) in production; SQLite locally |
| PDF | PyMuPDF extraction; ReportLab (EN reports); WeasyPrint (Indic reports) |
| ML | scikit-learn TF-IDF + logistic regression (in-repo artifact v1.0.0) |
| AI orchestration | LangGraph (checkpointed agents), TF-IDF RAG, optional LLM explainer |
| MCP | `mcp` python SDK 2.x, Streamable HTTP transport |
| Delivery | Resend (email), Meta WhatsApp Cloud API — both official APIs |
| Hosting (target) | Vercel (frontend) · Render/Railway/Fly (API+MCP) · Supabase (PostgreSQL) |

## 5. How the analysis pipeline works

1. **Upload & validate** — size/MIME/magic-byte checks; encrypted PDFs rejected politely.
2. **Extract** — per-page text, sections, clauses, tables, fields (OCR path for scans).
3. **Classify** — ML model labels each clause (coverage, exclusion, waiting period…)
   and extracts entities (amounts, percentages, durations) with review thresholds.
4. **Hybrid engine** — 17 insurance rules (waiting periods, copayment, room rent,
   sub-limits, maternity, PED, exclusions…) run over ML output + verbatim text
   fallbacks; conflicting clauses are surfaced as conflicts, never averaged away.
5. **Present** — findings are composed into Pros / Cons / Questions with evidence
   links; anything unsupported is labelled, never stated as fact.
6. **Report** — the saved result renders to a versioned PDF in the chosen language.

## 6. AI / ML details (measured, not marketed)

- Dataset: 838 annotated clauses (489 train / 108 dev / 241 test), 14 multilabel classes.
- Test multilabel micro-F1 **0.8739**; entity exact-match micro-F1 **0.8738**
  (Step 15 re-evaluation; `docs/ai-evaluation-report.md`).
- Hybrid eval on controlled policies: category recall 1.0, **0 findings without
  evidence, 0 fabricated numbers** across the eval set.
- Assistant eval: answerable questions answered with correct values + citations;
  unanswerable/injected questions refused to `not_found`/grounded-only responses.
- No claim of perfect understanding: clauses can be misclassified, scans can
  mis-extract, and translations are template-based. The UI labels predictions and
  unsupported items accordingly.

## 7. RAG assistant

Document-scoped TF-IDF retrieval over the uploaded policy's clauses. Answers must
pass subject-grounding checks (distinctive question terms must appear in the cited
evidence) or the assistant returns `not_found` / `conflicting` with both clauses —
including when a document contradicts itself. Conversations persist per user/document;
the default explainer is deterministic (no external LLM call), with an optional
guarded LLM provider if configured.

## 8. LangGraph agent

Checkpointed graphs wrap the existing services — they orchestrate, never replace:
new-document analysis, explicit coverage questions, report generation, and
email-preview preparation. Injected failures land the run in `failed` with a safe
error; agent email intents can only ever produce a `pending_confirmation` preview,
never a send.

## 9. MCP server

`cd backend && python -m mcp_server.server` — Streamable HTTP on `:8001`, same JWTs
as REST, per-user rate/body limits, envelope-shaped errors, full audit logging.
Tools: `get_policy_summary`, `get_policy_findings`, `get_policy_evidence`,
`get_questions_to_ask`, `get_policy_report`, `generate_policy_report`,
`send_policy_report_email`, `send_policy_report_whatsapp` (delivery tools are
confirmation-gated exactly like REST). Verified live against `mcp` SDK 2.x in Step 16.

## 10. Report delivery (email & WhatsApp)

Both channels follow **preview → confirm → send**: the user reviews recipient and
content, confirms once (single-use, TTL-bound, idempotent), and only then does the
provider get called. Webhooks are signature-verified (Svix for Resend, HMAC-SHA256
for Meta) with replay dedup and status tracking. Without provider credentials the
system honestly records `provider_not_configured` — previews still work, nothing is
sent. No unofficial WhatsApp automation is used; no agent or background process can
send without explicit user confirmation.

## 11. Multilingual support

10 languages across UI, analysis text, assistant answers, PDF reports, and delivery
previews, driven by a deterministic translation service (92 UI strings × 10 languages
plus template-based findings; anything it cannot translate exactly falls back to
English and says so). Indic PDFs use WeasyPrint with bundled Noto fonts for correct
script shaping. No machine-translation or LLM credentials are configured in this
environment, so free-text fallback to English is the honest default; no
native-speaker review has been done and none is claimed.

## 12. Security posture

PBKDF2-HMAC-SHA256 (600k iterations), short-lived HS256 JWTs with type/expiry
checks, production startup refusing weak/default JWT secrets and disabling API
docs, owner-scoped authorization on every route and MCP tool (cross-user access
returns 404), upload attack validation, bounded request reads, per-IP auth rate
limits, signed webhooks, idempotent delivery, and logs that exclude
passwords/keys/tokens/document text. Step 15's audit found and fixed 7 defects;
Step 16 closed the Starlette/MCP dependency gate (K1) — details in
`docs/security-audit.md`, `docs/production-readiness-review.md`.

## 13. Screenshots

Genuine captures from the running app (`screenshots/`):

| View | File |
|---|---|
| Dashboard (desktop + mobile) | `01-dashboard-desktop.png`, `10-dashboard-mobile-375.png` |
| Upload processing | `02-processing.png`, `14-processing-real.png` |
| Analysis overview (real backend) | `15-analysis-real-backend.png` |
| Pros / Cons | `30-analysis-pros-cons-top.png` |
| Questions to Ask | `33-questions-copy-feedback.png` |
| Evidence (expanded clause) | `04-evidence-expanded.png`, `31-analysis-evidence-open.png` |
| Assistant (answered + evidence) | `34-assistant-answered.png`, `35-assistant-evidence.png` |
| Language switch (Telugu UI/assistant) | `54-step14-analysis-te.png`, `56-step14-assistant-te.png` |
| Report ready + sample PDF page | `38-report-ready.png`, `41-sample-report-page1.png` |
| MCP client calls | `44-mcp-client-calls.png` |
| Email / WhatsApp flows | `45-email-form.png`, `49-whatsapp-form.png` |
| Mobile analysis (Step 15 audit) | `59-step15-analysis-375.png`, `62-step15-analysis-hi-390.png` |

## 14. Project structure

```
frontend/            Next.js app (dashboard, analysis, extraction/ML/hybrid inspectors,
                     assistant, reports, delivery previews, /privacy, /terms)
backend/
  app/               FastAPI app: api routes, services (extraction, ML, hybrid rules,
                     RAG assistant, LangGraph agent, reporting, email/WhatsApp), models
  ml/                dataset, training, versioned model artifact, inference
  mcp_server/        MCP server (8 tools) + security middleware
  tests/             161 backend tests (Steps 3–15 suites incl. security regression)
  eval_step15.py     AI evaluation harness + results JSON
docs/                80+ step docs (architecture, security, evals, deployment)
screenshots/         genuine UI captures per step
samples/             sample generated report PDFs
```

## 15. Local development

Prereqs: Python 3.13 venv (backend), Node 20+ (frontend). No PostgreSQL needed
locally — SQLite dev DB is the sandbox default.

```bash
# Backend API (:8000)
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # local defaults; NEVER commit real secrets
DATABASE_URL="sqlite+aiosqlite:///./dev.db" JWT_SECRET=dev-only-change-me \
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
.venv/bin/python -m pytest tests/ -q     # 161 tests

# MCP server (:8001) — same JWT_SECRET + DATABASE_URL as the API
MCP_TRANSPORT=streamable-http MCP_PORT=8001 python -m mcp_server.server

# Frontend (:3000) — /api/v1 proxies to the backend; leave unset for labelled mock mode
cd frontend && npm install
NEXT_PUBLIC_API_BASE_URL=/api/v1 BACKEND_INTERNAL_URL=http://127.0.0.1:8000 npm run dev
# production: npm run build && NEXT_PUBLIC_API_BASE_URL=/api/v1 npm start
```

⚠️ Dev-server trap: without `NEXT_PUBLIC_API_BASE_URL=/api/v1` the UI silently
uses the clearly-labelled mock service with fictional data. The two modes are
never mixed.

## 16. Environment variables

Complete, safe templates: `backend/.env.example`, `frontend/.env.example`;
production rules in `docs/production-environment-setup.md`. Highlights:
`ENVIRONMENT=production` (enables guardrails), `DATABASE_URL`
(PostgreSQL/Supabase pooler), `JWT_SECRET` (≥32 chars, shared by API+MCP),
`CORS_ORIGINS` (exact frontend origin), `STORAGE_ROOT` (private, persistent),
optional `LLM_*` / `RESEND_*` / `WHATSAPP_*` (empty = feature off, honestly
reported), `MCP_*` for the MCP server.

## 17. Testing

- **161 backend tests, all passing** (pytest; incl. 22 Step-15 security tests:
  auth attacks, IDOR sweeps, upload attacks, webhook forgery/replay, prompt
  injection, idempotent delivery, ML regression tests for fixed defects).
- Browser E2E: 34/34 checks across 5 viewports (Step 15; screenshots 59–62).
- AI evaluation harness (`backend/eval_step15.py`): ML F1, hybrid fabrication
  checks, assistant groundedness (numbers in §6).
- Step 16 live production-mode verification: production build smoke (6 routes,
  headers, API rewrite) + API/MCP/report E2E **14/14**
  (`docs/production-verification-report.md`).

## 18. Build status by step

| Step | Scope | State |
|---|---|---|
| 1 | Repository audit & architecture planning | ✅ Complete |
| 2 | Frontend UI | ✅ Complete (mock-backed; real API since Step 3) |
| 3 | Backend workflow & database (FastAPI, auth, upload, jobs) | ✅ Complete |
| 4 | PDF processing & extraction | ✅ Complete (OCR needs host Tesseract for scans) |
| 5 | ML clause classification & entities | ✅ Complete (model v1.0.0) |
| 6 | Hybrid analysis engine (rules + RAG + explainer) | ✅ Complete |
| 7 | Pros/Cons/Questions dashboard | ✅ Complete |
| 8 | RAG policy assistant | ✅ Complete |
| 9 | LangGraph orchestration | ✅ Backend complete (frontend stage UI pending) |
| 10 | PDF report generation | ✅ Complete |
| 11 | MCP server (8 tools) | ✅ Complete (migrated to mcp 2.x in Step 16) |
| 12 | Email delivery (Resend) | ✅ Complete — send needs `RESEND_API_KEY` + verified domain |
| 13 | WhatsApp delivery (Meta) | ✅ Complete — send needs Meta credentials + template approval |
| 14 | Multilingual (10 languages) | ✅ Complete (deterministic; honest English fallback) |
| 15 | Testing & security audit | ✅ Complete — 161 tests, 34/34 E2E, 7 defects fixed |
| 16 | Production deployment & portfolio launch | 🔶 Code complete & verified locally (161 tests on upgraded stack; prod build + live E2E 14/14; Privacy/Terms pages). **Public deployment pending provisioning** (git repo, Supabase project, backend host, Vercel project) — exact steps in `docs/production-deployment-architecture.md` |

## 19. Deployment status & roadmap

Designed target: **Vercel** (frontend) + **Render/Railway/Fly** (API+MCP,
≥2 GB, persistent disk) + **Supabase PostgreSQL** (ap-south-1) +
private object storage as the storage migration path. Connected Supabase/Vercel
accounts were inventoried read-only in Step 16; no PolicyLens resources exist yet
and none were created (costs/approvals pending). Remaining launch checklist:
provision per `docs/production-deployment-architecture.md` §6 → set production
env/secrets → verify PostgreSQL wire + pooler → run §13 E2E on the public URLs →
upgrade Next.js (K2) or accept the risk explicitly → enable monitoring/alerts.
Full classification: `docs/production-readiness-review.md`.

## 20. Known limitations (honest list)

- Public deployment not yet provisioned (see §19); no live URL exists.
- Next.js 14.2.21 carries 6 npm-audit findings; the fix is a breaking major
  upgrade (scheduled, not rushed) — K2.
- No PostgreSQL wire verification yet (SQLite-only evidence so far).
- Uploads/reports use local-disk storage until the object-storage migration;
  production hosts must provide persistent disks meanwhile.
- Jobs run in-process (single instance); a durable queue (Celery/RQ) is the
  scale-out path.
- Email/WhatsApp sends need provider credentials (Resend verified domain;
  Meta business verification + template approval) and explicit user confirmation
  per send.
- Translations are deterministic templates (no MT/LLM configured; occasional
  honest English fallback); Indic PDF text-extraction of some conjuncts is
  garbled on copy-paste (visual rendering is correct) — K4.
- JWTs live in browser `localStorage` (httpOnly-cookie migration planned).
- OCR depends on host Tesseract; scanned-only PDFs degrade to `review_required`
  where unavailable. No native-speaker translation review; no compliance
  certification is claimed.

## 21. Documentation map

- Step 16 (this launch): `docs/production-readiness-review.md`,
  `production-deployment-architecture.md`, `production-environment-setup.md`,
  `database-deployment.md`, `file-storage-security.md`,
  `monitoring-and-recovery.md`, `privacy-and-data-handling.md`,
  `production-verification-report.md`.
- Step 15: `docs/comprehensive-test-plan.md`, `test-execution-report.md`,
  `security-audit.md`, `api-test-report.md`, `ai-evaluation-report.md`,
  `performance-test-report.md`, `known-issues.md`, `deployment-readiness-checklist.md`.
- Steps 1–14: architecture/ML/engine/MCP/delivery/multilingual design + test docs
  throughout `docs/` (see `docs/development-log.md`).

## 22. Author & contact

Built by **Yashwanth Badakala** — full-stack AI engineer. PolicyLens AI was
designed and delivered end-to-end across 16 steps: Next.js frontend, FastAPI +
PostgreSQL-targeted backend, a trained scikit-learn clause classifier, a
17-rule insurance engine with conflict detection, evidence-grounded TF-IDF RAG,
LangGraph agent orchestration, an authenticated MCP tool server, confirmation-gated
email/WhatsApp report delivery, and deterministic multilingual reporting in 10
languages — held to a 161-test suite, browser E2E, AI evaluations, and security
audits at every stage, with limitations documented rather than glossed.

Contact: repository owner (see hosting profile once the public repo is published).
Demo inquiries and data-deletion requests: University email on file with the
portfolio (see linked portfolio project).
