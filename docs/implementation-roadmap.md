# Implementation Roadmap — PolicyLens AI (16 Steps)

> Repository-specific plan. **Baseline is greenfield** (Step 1 found no existing code). Early steps scaffold from scratch; later steps reuse components built earlier. Each step lists objectives, reusable files, files likely to change, dependencies, tasks, testing, completion criteria, and risks/blockers.

---

## Step 1 — Existing repository audit & architecture planning ✅ (this step)
- **Objectives**: Inspect repo, design architecture, produce planning docs.
- **Reuse**: none (empty workspace).
- **Files**: `docs/*` (created in Step 1).
- **Dependencies**: none.
- **Tasks**: filesystem audit, write 13 planning docs + roadmap.
- **Testing**: n/a (planning only).
- **Completion**: all `docs/` artifacts present and consistent; user approval to proceed.
- **Risks**: none (read-only). **Blocker**: none.

## Step 2 — Simplified frontend UI development
- **Objectives**: Build the simple, wireframe-driven UI (upload → results → delivery).
- **Reuse**: `docs/ui-redesign-plan.md`, `docs/product-workflow.md`, Finding schema contract.
- **Files**: `frontend/app/*`, `frontend/components/*`, `frontend/lib/api.ts`, `frontend/lib/types.ts`.
- **Deps**: Next.js, React, TS, Tailwind; React Query/SWR; (later) API client.
- **Tasks**: scaffold Next.js; Sidebar+UploadDropzone; ProcessingStatus; PolicyOverview/ProsList/ConsList/QuestionsList; AssistantChat; ReportDownload + Email/WhatsApp preview modals; responsive + a11y; error/loading states.
- **Testing**: component tests (RTL); visual check vs wireframe; mock API.
- **Criteria**: a user can upload (mocked) and see results UI with evidence chips; delivery modals require confirm.
- **Risks**: wireframe asset missing → confirm with user. **Blocker**: none.

## Step 3 — Backend workflow & database integration
- **Objectives**: FastAPI app, SQLAlchemy models, Alembic migrations, PostgreSQL, object storage, auth, background jobs.
- **Reuse**: schema from `docs/database-change-plan.md`, Finding schema.
- **Files**: `backend/app/main.py`, `backend/app/api/v1/routers/*`, `backend/app/models/*`, `backend/app/schemas/*`, `backend/app/core/*`, `alembic/`.
- **Deps**: FastAPI, SQLAlchemy 2 (async), asyncpg, Alembic, pydantic-settings, psycopg/Redis (jobs), JWT auth.
- **Tasks**: project scaffold; models + first migration; config + secrets pattern; auth; upload endpoint + storage; status endpoint; background task runner; error middleware.
- **Testing**: Pytest + HTTPX; migration up/down; authz tests.
- **Criteria**: documents can be uploaded, stored, and status tracked; DB schema matches plan.
- **Risks**: migration drift; secret handling. **Blocker**: needs DB + storage provisioning (local docker ok).

## Step 4 — Insurance PDF processing & information extraction
- **Objectives**: Validation, PDF text+OCR, table extraction, clause segmentation with page refs, structured field extraction, chunking.
- **Reuse**: `backend/app/services/` layout; Document model (Step 3).
- **Files**: `backend/app/services/docproc/*` (validate, extract, ocr, segment, structure, chunk).
- **Deps**: PyMuPDF, pdfplumber, pytesseract+Tesseract, pikepdf.
- **Tasks**: validation; text+table extraction; OCR fallback; clause segmentation preserving pages; structured extraction (regex + LLM); chunking with metadata; persist chunks + fields.
- **Testing**: unit tests on synthetic PDFs; assert page-number preservation; table accuracy.
- **Criteria**: uploaded PDF yields clauses with correct page refs + structured fields.
- **Risks**: scanned/image-heavy PDFs; inconsistent layouts. **Blocker**: OCR engine availability.

## Step 5 — Insurance dataset preparation & ML development
- **Objectives**: Build synthetic dataset; train/evaluate 10 ML capabilities (baselines).
- **Reuse**: clause/field outputs (Step 4); `ml_execution_records`.
- **Files**: `backend/app/services/ml/*`, `data/synthetic/`, `notebooks/`.
- **Deps**: scikit-learn, sentence-transformers, (later) transformers; labeling tooling.
- **Tasks**: synthetic policy generator + gold labels; TF-IDF baselines for caps 1–9; NER for 9–10; calibration; evaluation harness. **No production training on real data.**
- **Testing**: per-class P/R/F1, confusion matrix, calibration curves; store in `evaluation_records`.
- **Criteria**: baselines meet initial thresholds; confidence calibrated; low-conf → review flag.
- **Risks**: label quality; class imbalance (exclusions). **Blocker**: none (synthetic data).

## Step 6 — Hybrid insurance analysis engine
- **Objectives**: Deterministic rule engine + ML + RAG glue producing validated findings.
- **Reuse**: structured fields (Step 4), ML (Step 5), Finding schema (evidence-validation-plan), RAG (Step 8 partial).
- **Files**: `backend/app/services/rules/*`, `backend/app/services/analysis/*`.
- **Deps**: rules engine (plain Python), retriever (Step 8).
- **Tasks**: implement 9 rule categories; wire ML inputs; evidence retrieval per finding; assemble `analysis_findings`.
- **Testing**: golden synthetic policies; rule unit tests; evidence-status correctness.
- **Criteria**: findings carry excerpt+page+status; missing info → Not found/Requires review (never assumed).
- **Risks**: rule/ML conflict handling. **Blocker**: depends on Steps 4–5.

## Step 7 — Pros, Cons & Questions generation
- **Objectives**: Turn validated findings into Pros/Cons/Questions via LLM explanation.
- **Reuse**: findings (Step 6), Finding schema, LLM layer (Step 8/9).
- **Files**: `backend/app/services/analysis/pros_cons.py`, `questions.py`.
- **Deps**: LLM provider.
- **Tasks**: map findings → Pros (advantages w/ evidence), Cons (limits + why-matters), Questions (gaps/ambiguities + reason+source); LLM explains, never asserts; neutral stance on restrictions.
- **Testing**: gold answers for pros/cons accuracy; ensure every item has evidence.
- **Criteria**: each Pros/Cons/Question references a page + excerpt.
- **Risks**: LLM inventing conditions → guardrail tests. **Blocker**: LLM provider access (Step 9).

## Step 8 — RAG & LLM assistant integration
- **Objectives**: ChromaDB indexing + citation-aware retrieval; follow-up Q&A.
- **Reuse**: chunks (Step 4), embeddings, Finding schema, Document model.
- **Files**: `backend/app/services/rag/*` (embed, index, retrieve), assistant endpoint.
- **Deps**: chromadb, sentence-transformers, LLM SDK.
- **Tasks**: embed chunks → ChromaDB w/ metadata; retrieval returning excerpt+page; RAG prompt requiring citations; assistant endpoint answers follow-ups; reject unsupported.
- **Testing**: Recall@K/Precision@K/MRR, citation accuracy; unsupported-answer-rate ≈0.
- **Criteria**: follow-up answers cite real pages; no fabrication.
- **Risks**: retrieval noise; multilingual embedding quality. **Blocker**: vector store + LLM access.

## Step 9 — LangGraph agent integration
- **Objectives**: Orchestrate classify→rules→retrieve→validate→generate→answer as a graph.
- **Reuse**: all services above; LangGraph.
- **Files**: `backend/app/agents/graph.py`, `nodes/*`, `state.py`, `tools/*`.
- **Deps**: langgraph, langchain-core.
- **Tasks**: define State; nodes for each stage; edges/conditions (missing evidence→review; safety gate before generation); tools `retrieve_clause`, `get_finding`, `list_questions`; conversation memory.
- **Testing**: graph invocation tests on synthetic docs; safety-gate tests.
- **Criteria**: end-to-end analysis runs via graph; assistant multi-turn works.
- **Risks**: graph debugging complexity. **Blocker**: depends on Steps 6–8.

## Step 10 — PDF report generation
- **Objectives**: ReportLab report service (detailed/short, multilingual, versioned, secure).
- **Reuse**: findings (Step 6/7), overview, `analysis_reports`/`report_versions`, report-generation-plan.
- **Files**: `backend/app/services/report/*`, report endpoints.
- **Deps**: reportlab, i18n strings.
- **Tasks**: 12-section layout; variants; language rendering; storage+versioning; owner-scoped download (signed URL).
- **Testing**: section presence, page-ref correctness, language, disclaimer always present.
- **Criteria**: downloadable PDF with evidence + disclaimer; versions immutable.
- **Risks**: layout regression. **Blocker**: none.

## Step 11 — MCP server & tool architecture
- **Objectives**: Official Python MCP SDK server with tool registry + logging + authZ hooks.
- **Reuse**: delivery models, auth (Step 3), report endpoints.
- **Files**: `backend/app/mcp/server.py`, `tools/*`, registry, logging.
- **Deps**: `mcp` Python SDK.
- **Tasks**: MCP server; register tools (email/whatsapp); execution logging; pre-call ownership verification; error contracts.
- **Testing**: tool invocation with mock providers; authZ rejection tests.
- **Criteria**: MCP exposes both tools; logs who/when/which report.
- **Risks**: MCP transport/config. **Blocker**: none (mock providers ok).

## Step 12 — MCP email integration
- **Objectives**: Real `send_policy_report_email` via authorized provider.
- **Reuse**: MCP server (Step 11), `email_delivery_records`, preview+confirm UX (Step 2).
- **Files**: `backend/app/mcp/tools/email.py`, provider adapters (Resend/Gmail/Graph).
- **Deps**: chosen provider SDK + credentials (requires approval).
- **Tasks**: provider selection; OAuth/API-key auth; send flow w/ preview+confirm; idempotency; status recording; error handling.
- **Testing**: sandbox/test-mode sends; invalid recipient; duplicate prevention; status verification.
- **Criteria**: confirmed emails deliver in test mode; failures recorded.
- **Risks**: provider cost/quota; consent scopes. **Blocker**: **user approval + credentials required.**

## Step 13 — MCP WhatsApp integration
- **Objectives**: Real `send_policy_report_whatsapp` via Meta Cloud API (or BSP).
- **Reuse**: MCP server (Step 11), `whatsapp_delivery_records`, preview+confirm UX.
- **Files**: `backend/app/mcp/tools/whatsapp.py`, provider adapter, webhook receiver.
- **Deps**: WhatsApp Cloud API + webhook + credentials (requires approval).
- **Tasks**: number validation (E.164); consent capture; template registration; send flow w/ preview+confirm; expiring scoped links (not public); webhook signature verification + status update.
- **Testing**: test-mode sends; consent block; invalid number; webhook event reconciliation; unauthorized report_id rejection.
- **Criteria**: confirmed messages deliver in test mode; statuses reconciled via webhook.
- **Risks**: template/policy compliance; webhook security. **Blocker**: **user approval + business account + credentials required.**

## Step 14 — Multilingual AI & report generation
- **Objectives**: Support EN + Telugu/Hindi/Tamil/Kannada/Malayalam/Bengali/Marathi/Gujarati/Punjabi across detection, extraction, retrieval, reports.
- **Reuse**: multilingual embeddings, i18n strings (Step 10), extraction (Step 4), RAG (Step 8).
- **Files**: `backend/app/services/i18n/*`, locale resource files, terminology glossaries.
- **Deps**: multilingual model, translation service (optional).
- **Tasks**: language detection; terminology preservation; multilingual retrieval; per-language report rendering; UI language selector.
- **Testing**: per-language report correctness; terminology consistency; retrieval in non-EN.
- **Criteria**: reports generate accurately in target languages with preserved terms.
- **Risks**: low-resource language quality. **Blocker**: model/locale coverage.

## Step 15 — Comprehensive testing & security
- **Objectives**: End-to-end + security coverage.
- **Reuse**: all test harnesses (Steps 5–13), `evaluation_records`.
- **Files**: `backend/tests/*`, `frontend/tests/*`, `e2e/*`, `.github/workflows/*`.
- **Deps**: pytest, HTTPX, RTL, Playwright, security scanner.
- **Tasks**: e2e happy path + failure paths; security tests (authz, expired links, no PII leakage, MCP injection); CI pipeline; load/edge tests.
- **Testing**: full suite green; security gates pass.
- **Criteria**: all evaluation gates met; no critical security findings.
- **Risks**: coverage gaps. **Blocker**: none.

## Step 16 — Production deployment & portfolio launch
- **Objectives**: Deploy backend + frontend; launch.
- **Reuse**: Docker/compose (infra), Vercel (connected) for frontend.
- **Files**: `Dockerfile.*`, `docker-compose.yml`, CI/CD, Vercel project, env config.
- **Deps**: Docker, PostgreSQL, ChromaDB, Vercel (connected), domain/SSL, secret manager.
- **Tasks**: containerize; compose for postgres+chroma; CI deploy; Vercel frontend deploy; secrets via manager; monitoring/logging; docs + portfolio writeup.
- **Testing**: staged deploy; smoke tests; rollback plan.
- **Criteria**: app live; email/WhatsApp in test/sandbox or production per approval; monitoring on.
- **Risks**: provider credentials for email/WhatsApp not yet supplied. **Blocker**: **user approval for external services + credentials (Steps 12–13).**

---

## Approval & external-service summary (for the user)
- **Requires your approval / credentials**: Step 12 (email provider + creds), Step 13 (WhatsApp Business account + creds), Step 16 (production secrets, domains).
- **External services needed**: Email provider (Resend/Gmail/Graph), WhatsApp Cloud API, LLM provider, PostgreSQL, ChromaDB, Vercel (frontend).
- **Nothing in Step 1 required external services** — it was inspection/planning only.
