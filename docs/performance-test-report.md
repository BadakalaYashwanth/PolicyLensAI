# Step 15 — Performance & reliability report

Measured live against the running sandbox servers (2 GB RAM class host,
SQLite, dev-mode Next.js). These are **sandbox measurements**, not
production capacity claims. Reproduce with the httpx probe described in
`docs/test-execution-report.md` (script retained in the session evidence;
numbers below are the recorded output).

## Latencies (single client)

| Operation | Result |
|---|---|
| `GET /api/v1/health` (n=20) | mean 3.3 ms, p50 1.1 ms, p95 44.5 ms (first-hit outlier) |
| Login (PBKDF2 600k iterations included) | ≈160 ms |
| Upload + analyse, 30-page synthetic policy (extraction + ML + hybrid + presentation) | **7.67 s** end-to-end |
| Assistant answer (live server, n=10 mixed questions) | mean 94 ms, p50 62 ms, p95 217 ms |
| Assistant answer (in-process ASGI, eval harness) | mean ≈20 ms |
| English PDF report (full, 4 pp) | 0.64 s generation |
| Indic PDF reports (full, 5 pp each × 9 languages) | 0.73–1.29 s each (0.5 s polling resolution) |
| Telugu full report 12 pp (Step 14 measurement) | ≈3.9 s |
| Frontend `/` load (dev server, full body) | ≈276 ms |

## Concurrency probe

8 parallel assistant conversations (create + ask): wall time 0.34 s, all
200s, per-request 52–161 ms. No errors, no queue collapse at this scale.
This is a smoke probe only — it does **not** establish production
throughput; the sandbox shares CPU with the Next dev server and pytest
history shows memory pressure when all services run concurrently.

## Memory / resources

API process RSS ≈383 MB before and ≈381 MB after processing the 30-page
document (model + TF-IDF structures are loaded at startup; per-document
processing did not grow RSS measurably). Background jobs are in-process
asyncio tasks — a restart loses in-flight work (documented Step 9
behaviour: runs reconcile to `interrupted` and can resume from checkpoints).

## Reliability observations

- Processing failures (corrupt/encrypted/blank PDFs) terminate cleanly with
  typed statuses; polling endpoints never 5xx.
- Duplicate submissions are safe: re-upload → 409, re-analyse → 202/409
  class, agent runs dedupe per user+document.
- The known sandbox constraint (JuiceFS stalls, 2 GB RAM) caused transient
  server slowness during the session; no application-level instability was
  observed once the filesystem recovered. Servers must be stopped before
  heavy pytest runs in this environment (recorded in prior steps).

## Bottlenecks / recommendations (honest)

1. End-to-end analysis time is dominated by extraction + ML + hybrid stages
   (~0.25 s/page on the 30-page probe, sandbox CPU). Production: scale API
   workers horizontally; keep per-request work off the request path (already
   the job model).
2. WeasyPrint report generation is the slowest single render path
   (12-page Telugu ≈3.9 s) — acceptable inside the async job model; cache
   per (analysis, language, type) if report volume grows.
3. Login cost is dominated by the intentional PBKDF2 work factor — keep.
4. No database query hot-spots were observed at this scale (owner-scoped
   indexed lookups); revisit with PostgreSQL + `EXPLAIN` in Step 16.

**No scalability claim is made beyond these measurements.**
