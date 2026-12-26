# PolicyLens AI — Monitoring, Reliability & Recovery (Step 16 §11)

## 1. What exists today

| Signal | Source | Notes |
|---|---|---|
| API health | `GET /api/v1/health` → `{"status":"ok","service":"policylens-api","version":"step3"}` | Unaffected by DB state; used by platform health checks |
| Job/analysis status | DB rows polled by UI (`processing_status`, `hybrid_status`, report `status`) | Stuck-row detection possible from these fields |
| Structured app logs | Python `logging` (`policylens.*`): job lifecycle, MCP audit (`mcp_tool_call tool=… user=… outcome=… latency_ms=…`), MCP HTTP rejections, webhook outcomes | **Log hygiene by design:** ids, statuses, latencies, error codes only — never passwords, tokens, API keys, document text, or full PII (Step 12/13/15 practice) |
| Auth failures | 401s + `mcp_http_rejected reason=…` lines | Visible in API/MCP logs |
| Delivery status | `email_deliveries` / `whatsapp_deliveries` rows (sent/read/failed + provider error codes) | Cost/usage visibility per user |

## 2. Gaps (honest) and the launch checklist

- **No error-tracking integration** (Sentry or equivalent) and no uptime
  monitor/alerts are configured — nothing could be provisioned without
  accounts/keys. Before public launch, add at minimum:
  1. External uptime check on `https://<frontend>/` and
     `https://api.<domain>/api/v1/health` (provider-native or a free
     uptime service), alerting the operator.
  2. Error tracking on API + MCP (exceptions with scrubbed vars) and on
     the frontend (`window.onerror`/Next instrumentation), if desired.
  3. Log alerts on spikes: HTTP 5xx rate, `job.missing`/`job.failed`
     lines, webhook signature failures, DB connection errors.
  4. Simple dashboards from platform metrics: request rate/latency,
     container memory (watch the ~383 MB baseline + WeasyPrint spikes
     against the 2 GB floor), DB connections/CPU (Supabase dashboard),
     storage growth.
- **AI/LLM cost visibility:** LLM mode is optional and off by default
  (deterministic templates). If `LLM_API_KEY` is ever set, wrap calls
  with per-user token/request budgets and log model + token counts
  (not prompt text) — token counters do not exist today because the
  default path makes no LLM calls. Resend/Meta usage is visible in
  `*_deliveries` rows + provider dashboards.

## 3. Failure modes & behaviour

| Failure | Behaviour (verified where noted) |
|---|---|
| DB unreachable | Requests 500 (fail at first query); health endpoint still answers — monitor DB separately (Supabase health) |
| Job process dies mid-run | Rows stay `queued`/`processing`; UI shows in-progress; reprocess endpoint recovers once unblocked (409 while active) — Step 15/16 |
| Provider keys absent | Email/WhatsApp record `provider_not_configured`; previews unaffected (Steps 12–13) |
| Provider outage / send failure | Delivery row `failed` with safe error code; no automatic retry-send without user confirmation (confirm-once semantics) |
| Corrupt/encrypted/blank PDF | Typed graceful failures (`pdf_encrypted`, validation 422s), never a crash loop (Step 15) |
| ML artifact missing | `ml_status` degrades; extraction/results preserved (Step 5 design) |
| Frontend API down | Error states with retry (no silent mock fallback when `NEXT_PUBLIC_API_BASE_URL` is set — mock mode exists only when deliberately unconfigured) |

## 4. Backup, recovery, rollback

- **Database:** Supabase backups per `database-deployment.md` §5; restore
  drill is a provisioning-time manual action.
- **Files:** DB rows + report regeneration cover reports; uploaded PDFs
  are the only irreplaceable objects — hence the persistent-disk/object-
  storage requirement in `file-storage-security.md`. Back up `STORAGE_ROOT`
  (or the bucket) on the same schedule as the DB.
- **Frontend rollback:** Vercel instant rollback to the previous
  deployment (one click / CLI) — no code change needed.
- **Backend rollback:** redeploy the previous image/commit on the backend
  host; pair with `alembic downgrade <prev>` **only** with a verified
  backup + explicit approval (downgrades are tested on SQLite; treat
  production downgrades as manual operations).
- **Config rollback:** platform env changes are versioned by the provider
  UI; keep a copy of the variable *names* (not values) in
  `production-environment-setup.md` (already the case).

## 5. Status

| Item | Status |
|---|---|
| Health endpoints + structured, secret-free logs | ✅ Implemented + verified live (Step 16) |
| Delivery/job status observability in DB | ✅ Implemented (Steps 12–13) |
| Uptime/error alerting, dashboards | 📋 Checklist above; **not configured** (needs accounts) |
| LLM cost controls | 📋 Not needed while LLM off; required before enabling |
| Backup/restore + rollback runbooks | 📋 Written; restore drill pending real infrastructure |
