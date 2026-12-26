# Existing System Audit — PolicyLens AI (Step 1)

> **AUDIT RESULT: NO EXISTING SYSTEM.**
> The workspace `/home/user` was empty at the start of Step 1. A full filesystem scan found:
> - No git repository, no `package.json`, `requirements.txt`, `pyproject.toml`, `app.py`, `main.py`, `next.config.*`, `docker-compose.yml`, LangGraph, or ChromaDB artifacts.
> - The only `package.json` present is `/opt/playwright/package.json` (the sandbox browser tool), unrelated to this project.
>
> Per the strict execution rules ("Do not guess existing functionality", "Use actual file paths"), this document does **not** fabricate an audit. Instead it records the greenfield state and enumerates, per audit area, what the build must provide. Status legend used throughout: **IMPLEMENTED**, **PARTIAL**, **MISSING**, **UNTESTED**.

---

## A. Frontend Audit — **MISSING**

No frontend exists. The build must establish a Next.js (App Router) + React + TypeScript + Tailwind application with:

| Capability | Status | Notes |
|------------|--------|-------|
| Next.js config (`next.config.*`, App Router) | MISSING | Establish App Router at `frontend/app`. |
| PDF upload interface | MISSING | Large drop zone on initial screen. |
| Dashboard / document history | MISSING | `frontend/app/history`. |
| Policy overview / details | MISSING | |
| Pros & Cons components | MISSING | Must render evidence-backed findings. |
| Questions-to-Ask component | MISSING | |
| Assistant ("Ask About This Policy") | MISSING | Chat UI over RAG + LangGraph. |
| Settings | MISSING | Language, delivery prefs. |
| API integration layer | MISSING | Typed client for FastAPI. |
| Responsive layout / error / loading states | MISSING | |

**Reusable now:** none. **Duplicate/broken:** none (nothing exists).

---

## B. Backend Audit — **MISSING**

No backend exists. The build must establish a Python FastAPI service:

| Capability | Status | Notes |
|------------|--------|-------|
| FastAPI app & routers | MISSING | `backend/app/main.py`, `backend/app/api/v1/`. |
| Pydantic schemas | MISSING | Request/response contracts. |
| SQLAlchemy models + Alembic | MISSING | See `database-change-plan.md`. |
| PostgreSQL config | MISSING | Async engine (asyncpg). |
| AuthN/AuthZ | MISSING | Owner-scoped report access required for MCP. |
| Document upload & storage | MISSING | S3/local object store + DB metadata. |
| Background processing | MISSING | Celery/RQ or FastAPI BackgroundTasks. |
| Error handling | MISSING | RFC 9457-style problem responses. |

**No API endpoints exist.** Any endpoint documented in later sections is *proposed*, not discovered.

---

## C. Document Processing Audit — **MISSING**

No PDF pipeline exists. Must build:
- PDF text extraction (PyMuPDF / `pdfplumber`).
- OCR fallback (Tesseract) for scanned pages.
- Table extraction.
- Text cleaning & normalization.
- **Clause segmentation** preserving page numbers.
- **Chunking** with `page`, `clause_id`, `section` metadata (critical for citations).
- **Page-reference preservation** end-to-end.

**Accuracy of clause extraction is UNTESTED** (no corpus yet).

---

## D. AI & RAG Audit — **MISSING**

No embeddings, vector store, or retrieval exist. Must build:
- Embedding model (Sentence-Transformers, e.g. `paraphrase-multilingual-MiniLM-L12-v2` for multilingual).
- ChromaDB collection with metadata-aware indexing.
- Retrieval returning **exact excerpts + page numbers**.
- RAG prompts that require citations and reject unsupported claims.
- LLM provider with fallback (e.g. OpenAI → Anthropic → local).

**Cannot yet confirm clause retrieval with accurate page references — UNTESTED.**

---

## E. Insurance Intelligence Audit — **MISSING**

Nothing implemented for: coverage analysis, benefits, exclusions, waiting periods, co-payment, deductibles, room-rent restrictions, sub-limits, claim readiness, premium analysis, policy comparison, summaries, evidence validation. All are design targets (see `insurance-analysis-engine-plan.md`, `evidence-validation-plan.md`).

---

## F. LangGraph & Agent Audit — **MISSING**

No graph, state schema, nodes, or tools exist. Must build:
- Graph with nodes: classify → load context → retrieve → validate evidence → generate → respond.
- State schema carrying document id, findings, conversation history.
- Tools: `retrieve_clause`, `get_finding`, `list_questions`.
- Safety checks (no invented conditions) and explicit user confirmation gates for delivery.

---

## G. MCP Audit — **MISSING**

No MCP server, SDK usage, tool registry, or transports exist. Must build per official Python MCP SDK:
- MCP server exposing `send_policy_report_email` and `send_policy_report_whatsapp`.
- Tool registry, execution logging, auth (only authorized, owner-verified reports).
- Real provider invocation (Gmail/Microsoft Graph/Resend; WhatsApp Cloud API).

---

## H. Multilingual Audit — **MISSING**

Target languages: English, Telugu, Hindi, Tamil, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi. Must build:
- Language detection, translation (preserve insurance terminology), multilingual embeddings/retrieval, per-language report generation.
- **No multilingual capability exists yet.**

---

## I. Infrastructure & Testing Audit — **MISSING**

No Docker, Compose, CI, env config, logging, monitoring, or tests exist. Vercel was connected as a candidate deploy target (frontend) but not configured. Must establish:
- `Dockerfile` + `docker-compose.yml` (frontend, backend, postgres, chroma).
- GitHub Actions CI (lint, type-check, pytest, frontend tests, e2e).
- Structured logging + basic monitoring.
- Pytest/HTTPX backend tests, frontend component tests, e2e, security tests.

---

## Summary of missing functionality (must-build list)
1. Frontend (Next.js/React/TS/Tailwind) — all screens.
2. FastAPI backend + schemas + SQLAlchemy/Alembic + PostgreSQL.
3. PDF/OCR/table extraction + clause segmentation + page-preserving chunking.
4. Embeddings + ChromaDB + citation-aware RAG.
5. Insurance intelligence (rule engine + structured extraction).
6. LangGraph agent orchestration.
7. MCP server + email/WhatsApp tools.
8. Multilingual pipeline.
9. Docker/CI/testing/security.
10. PDF report generation (ReportLab).

**Approval needed before Step 2:** confirmation that a greenfield build (not extension of existing code) is the intended path, and acceptance of the baseline stack choices in `current-architecture.md`.
