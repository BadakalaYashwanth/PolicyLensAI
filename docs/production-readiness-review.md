# PolicyLens AI — Production Readiness Review (Step 16 §1)

Date: 2026-12-26. Inputs: Step 15 docs (`comprehensive-test-plan.md`,
`test-execution-report.md`, `security-audit.md`, `api-test-report.md`,
`ai-evaluation-report.md`, `performance-test-report.md`, `known-issues.md`,
`deployment-readiness-checklist.md`) re-read and re-verified against the
current tree. This review classifies what remains before a public launch.
It makes **no** production-readiness claim: the app is cleared for a
private/staging deployment on real hosts, not yet for an unmonitored public
launch (see verdict).

## 1. Method

- Re-ran the full backend suite on the upgraded dependency stack:
  **161 passed in 158.20s** (was 164.36s pre-upgrade).
- Re-ran dependency audits (`pip-audit`, `npm audit`).
- Restarted API (:8000), MCP (:8001), and the **production** frontend build
  (:3000) and ran a live fictional-data E2E (14/14 checks — see
  `production-verification-report.md`).
- Inventoried connected platforms read-only via the Supabase/Vercel
  connectors (no resources created/modified).

## 2. Step 15 gates — disposition

| Gate | Step 15 state | Step 16 disposition |
|---|---|---|
| K1 — starlette 0.41.3 pinned by `mcp==1.30.0`/`fastapi==0.115.6` | High (blocks deploy) | **CLOSED.** Upgraded to `fastapi==0.168.5`, `mcp==2.4.1`, `starlette==1.11.2`; MCP server/tools migrated `FastMCP`→`MCPServer`; test harness migrated (`tests/conftest.py::mcp_memory_client`, client `Tool.input_schema`). `pip-audit` no longer reports starlette/fastapi/mcp findings. |
| K2 — Next.js 14.2.21, `npm audit` 6 vulns | High (blocks deploy) | **OPEN (residual High).** Re-audit 2026-12-26: still 6 (1 moderate, 4 high, 1 critical), all via the pinned `postcss`/`next`; the only fix is `next@16.5.3` (breaking). Not applied in Step 16: a breaking framework major upgrade needs its own regression cycle and must not be rushed into the same change set as the backend upgrade. Production build + `next start` verified working. **Required before public launch; acceptable for staging/demo.** |
| K3 — Pillow CVE-2026-137940 (no upstream fix); pytest 8.3.4 (test-only) | Low | **OPEN (Low).** Pillow 13.0.0 — no fix version exists upstream. pytest is a dev-only dependency (not shipped); fix exists (9.0.3) but upgrading a major test framework mid-verification was judged riskier than the exposure. Revisit at next dependency pass. |
| K4 — Indic PDF text-extraction mojibake on some conjuncts | Low | **OPEN (Low, accepted).** Visual rendering verified correct (`screenshots/step15-report-te-p2.png`); copy-paste extraction of some conjuncts is garbled due to font subsetting's ToUnicode maps. |

### K1 migration side-effect found and fixed (production-relevant)

Newer FastAPI/Starlette run `BackgroundTasks` **before** yield-dependency
exit code. The `analyse` and `reprocess` endpoints relied on the implicit
post-response commit in `get_db`, so the background job's fresh session
could not see the queued rows (`job.missing`, jobs stuck `queued`).
Fixed by committing explicitly before `background_tasks.add_task(...)` in
both endpoints (`app/api/routes/documents.py`). All other scheduling sites
(ML/hybrid endpoints, LangGraph runner, report service) already committed
before scheduling. This bug would have broken analysis on **any** database
in production, not just tests.

## 3. Readiness inventory (verified 2026-12-26)

| Area | State | Evidence |
|---|---|---|
| Frontend (Next.js) | Prod build passes; routes incl. new `/privacy`, `/terms`; security headers; API rewrite | `next build` route table; curl 200 ×6 routes |
| Backend API | Health, auth, upload validation, jobs, ML, hybrid, reports, assistant, agent | 161 tests; live E2E 14/14 |
| Database | SQLAlchemy models + Alembic chain (last `c9d0e1f2a3b4`); SQLite-verified only | **PostgreSQL wire unverified** (no PG in sandbox; no Supabase project yet) |
| Auth | PBKDF2 600k, HS256 JWT, prod-secret guardrail, rate limits, ownership checks everywhere | Step 15 security audit + `test_step15.py`; live 401 checks |
| Upload/processing | Size/MIME/magic-byte validation, bounded read, encrypted-PDF rejection, OCR-degrades-honestly | Step 15 + live upload/analyse |
| ML/RAG | TF-IDF+logreg artifact v1.0.0 in-repo; entity F1 0.8738; document-scoped retrieval | Step 15 eval (`eval_step15_results.json`) |
| LLM | Optional; empty key ⇒ deterministic templates (default). No live-LLM verification | Documented limitation |
| LangGraph | Checkpointed agent runs; failure ⇒ `failed`; injection ⇒ preview-only | `test_step9.py`, Step 15 |
| Reports | ReportLab EN / WeasyPrint Indic; versioned; owner-only download | Live generate→ready→PDF (%PDF, 55,626 B) |
| MCP | 8 tools, JWT contextvar auth, envelope errors, rate/body limits; **migrated to mcp 2.x**, live streamable-HTTP verified | Live list/call + unauth-blocked checks |
| Email/WhatsApp | Preview→confirm→send; signature-verified webhooks; idempotency; **no credentials ⇒ `provider_not_configured`** | Steps 12–13 suites; no real sends made |
| Multilingual | 10 languages; UI/analysis/assistant/reports; STRINGS = **92 keys** × 10 langs (docs previously said 23 — corrected in Step 16 README) | Step 14 + live EN report |
| Storage | Local filesystem (`storage_service.py`), path-traversal-safe, private by construction | **Not yet object storage** — see §4 |
| Platform accounts | Supabase + Vercel connectors **enabled**; 2 INACTIVE unrelated Supabase projects; 4 unrelated Vercel projects; **no PolicyLens resources** | Connector read-only inventory 2026-12-26 |

## 4. Remaining issues by severity

### Critical
- **None open in code.** No unresolved critical vulnerabilities with a
  shipped fix withheld, and no known data-isolation defects (cross-user
  IDOR sweeps, MCP ownership, and delivery confirmations all verified in
  Steps 13/15 and re-run green in Step 16).

### High (must fix before unmonitored public launch)
1. **K2 — Next.js 14.2.21 / postcss audit findings (6).** Fix requires the
   breaking `next@16` upgrade. Plan as its own step with full browser E2E.
2. **Ephemeral-filesystem storage.** Uploads/reports live on the API host's
   local disk (`STORAGE_ROOT`). On hosts with ephemeral disks (Render free,
   Fly without volumes, serverless) a redeploy loses user documents.
   Mitigation before launch: persistent disk/volume on the API host, or the
   object-storage migration in `file-storage-security.md`.
3. **Deployment does not exist yet.** No backend host, no PolicyLens
   Supabase project, no Vercel project, no git repository in the workspace.
   Public launch is blocked on provisioning (exact steps in
   `production-deployment-architecture.md` §6), not on code.

### Medium
1. **PostgreSQL wire unverified.** Migrations/models are SQLite-verified;
   asyncpg + Supabase pooler behaviour (prepared statements, pooling) is
   designed-for but unproven until a real project exists.
2. **In-process job execution.** BackgroundTasks/`create_task` on a single
   instance: adequate now, but no durable queue, no cross-instance
   coordination, jobs lost on process death mid-run (rows stay
   `queued`/`processing`). Swap point: `app/services/job_service.py`.
3. **JWT in `localStorage`.** XSS would expose the token (mitigations in
   place: no `dangerouslySetInnerHTML`, strict CSP-able frontend). Moving
   to `httpOnly` secure cookies is a deliberate future auth refactor.
4. **No error-tracking/monitoring integration** (no Sentry etc.). Platform
   logs + health checks only — see `monitoring-and-recovery.md`.
5. **Startup env validation is partial.** `JWT_SECRET` is guarded in
   production; other required vars (e.g. `DATABASE_URL`) fail at first use,
   not at boot. Recommend a fail-fast checklist at deploy time
   (`production-environment-setup.md`).

### Low
1. Pillow CVE-2026-137940 — no upstream fix (K3).
2. pytest 8.3.4 test-only advisory — fix available (9.0.3), deferred (K3).
3. Indic PDF copy-paste mojibake on some conjuncts (visual output correct) (K4).
4. PyMuPDF `fitz` FutureWarning (upstream renamed to `pymupdf`); cosmetic.
5. Frame-ancestors/CSP headers deferred to deployment edge config
   (documented in `production-environment-setup.md`).
6. No native-speaker review of translations; no live LLM/MT, Resend, or
   Meta verification (no credentials) — all recorded as honest gaps since
   Step 14/15.

## 5. Verdict

**Cleared for:** private/staging deployment on the architecture in
`production-deployment-architecture.md` with fictional/demo data, and for
portfolio demonstration.

**Not cleared for:** unmonitored public launch until (a) K2 Next upgrade or
an accepted-risk decision with compensating controls (non-dev production
server only, WAF/edge rules), (b) durable private storage provisioned,
(c) PostgreSQL + pooler verified against a real Supabase project,
(d) production secrets set per `production-environment-setup.md`, and
(e) monitoring/alerts from `monitoring-and-recovery.md` in place.

No deployment URLs are claimed in this step because none were created.
