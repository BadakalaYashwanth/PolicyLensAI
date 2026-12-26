# PolicyLens AI — Privacy & Data Handling (Step 16 §12)

Companion to the in-app pages (`/privacy`, `/terms`, created in Step 16 and
linked in the sidebar support nav). This document is the operator-side
record; the web pages are the user-facing statements. Wording is kept
consistent between them.

## 1. Data inventory

| Data | Where it lives | Notes |
|---|---|---|
| Account email + password hash (PBKDF2-HMAC-SHA256, 600k iterations) | PostgreSQL `users` | Plaintext passwords never stored/logged |
| Uploaded policy PDFs | Private storage (`STORAGE_ROOT`, target: private bucket) | Never public URLs; owner-checked access |
| Extracted text, clauses, fields, tables | PostgreSQL | Derived from the user's own upload |
| ML predictions, hybrid findings, evidence excerpts | PostgreSQL | Every finding carries evidence refs or is marked unsupported |
| Assistant conversations/messages | PostgreSQL | Questions asked by the user about their own document |
| Agent runs/events | PostgreSQL | LangGraph execution records |
| Reports (PDF files) + metadata | Private storage + PostgreSQL | Regenerable from saved analysis |
| Delivery records (email/WhatsApp) | PostgreSQL | Recipient, status, provider error codes; bodies are the user-confirmed report only |
| Language preference | PostgreSQL (account) + browser localStorage | — |
| Auth token | Browser localStorage (frontend) | httpOnly-cookie migration is a known Medium item |
| Logs | Platform log storage | Ids/statuses/latencies/error codes only — **no** passwords, tokens, keys, document text, or full PII |

## 2. Processing & sharing

- Processing is performed by software running on the operator's backend
  (extraction, ML classification, rules, TF-IDF retrieval, deterministic
  template explanations). The optional LLM explainer is **off by default**;
  if an operator enables it, only short extracted snippets are sent to the
  configured endpoint — this must be disclosed in the Privacy page before
  enabling (currently not enabled anywhere).
- No advertising trackers, no data sale, no third-party analytics in the
  app.
- Outbound sharing happens only on explicit user action: confirmed
  email/WhatsApp report delivery to the recipient the user specified
  (preview → confirm → send; single-use, expiring confirmations).

## 3. Retention & deletion

- Retention: account-lifetime for documents/analyses (so users can reopen
  them); see the Privacy page wording.
- Deletion today: per-document delete (removes stored PDF + reports);
  account deletion via operator request (contact in README). In-app
  self-service account deletion is **not implemented** — recorded as a
  launch follow-up, honestly stated in the Privacy page rather than
  implied otherwise.
- Backups rotate per provider schedule; deletion propagates as backups
  expire (stated in the Privacy page).

## 4. User-facing statements (live in the Step 16 build)

- `/privacy` — what is collected, private storage, sharing-on-confirmation
  only, browser storage, retention/deletion-via-operator, contact
  (README-published operator contact; dedicated privacy address to be
  published before commercial launch). Explicitly **not** a certification
  or compliance claim.
- `/terms` — informational use only (**not legal/medical/financial
  advice**), AI/extraction/translation limitations, acceptable use,
  as-is/no-warranty, changes clause.
- AI disclaimer is additionally surfaced in-product: unsupported findings
  are labelled, assistant answers cite evidence or say "not found",
  ML inspection views label predictions as predictions.

## 5. Security controls supporting this policy

Owner-scoped queries on every read/write (404 for foreign ids); JWT auth
with production-secret guardrail; upload validation; signed webhooks;
MCP tool-level ownership + auth; rate limits; secret-free logging
(details: `security-audit.md`, `production-environment-setup.md`).

## 6. Status

| Item | Status |
|---|---|
| Privacy / Terms pages + in-app disclaimer posture | ✅ Implemented; verified live (HTTP 200 in prod build) |
| Data inventory + retention rules | ✅ Documented (this file) |
| In-app account deletion | ❌ Not implemented — operator-assisted, disclosed |
| Dedicated privacy contact address | 📋 Pending public launch (README contact meanwhile) |
| Compliance certifications | None claimed — none held |
