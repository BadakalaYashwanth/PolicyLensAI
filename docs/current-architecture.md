# Current (Baseline) Architecture — PolicyLens AI

> This document defines the **baseline architecture to be established** for the greenfield build. Nothing here exists yet; it is the target starting point that later steps extend. All paths are *proposed target paths*.

## 1. High-level component map

```
                          ┌─────────────────────────────┐
                          │   Next.js (App Router)        │
                          │   React + TS + Tailwind       │
                          │   - Upload, Dashboard,        │
                          │     Results, Assistant,       │
                          │     Report, Delivery UI       │
                          └───────────────┬───────────────┘
                                          │ HTTPS (typed API client)
                                          ▼
                          ┌─────────────────────────────┐
                          │   FastAPI (Python)            │
                          │   - /api/v1/documents         │
                          │   - /api/v1/analysis          │
                          │   - /api/v1/assistant         │
                          │   - /api/v1/reports           │
                          │   - /api/v1/delivery          │
                          └───┬───────────┬─────────┬─────┘
                    services  │           │         │ tools
            ┌─────────────────┼───────────┼─────────┼──────────────┐
            ▼                 ▼           ▼         ▼              ▼
     ┌────────────┐   ┌────────────┐ ┌────────┐ ┌─────────┐  ┌──────────┐
     │ Doc Proc.  │   │ Hybrid AI  │ │ Lang-  │ │ MCP     │  │ Storage  │
     │ (PDF/OCR/  │   │ Engine     │ │ Graph  │ │ Server  │  │ (Object) │
     │  Clause/   │   │ ML+Rules+  │ │ Agent  │ │ Email/  │  └──────────┘
     │  Extract)  │   │ RAG+LLM    │ │        │ │ WhatsApp│
     └─────┬──────┘   └─────┬──────┘ └────────┘ └────┬────┘
           │                │                         │
           ▼                ▼                         ▼
     ┌──────────┐    ┌──────────────┐          ┌──────────────┐
     │ ChromaDB │    │ PostgreSQL   │          │ Email/WA     │
     │ (vectors)│    │ (metadata,   │          │ Providers    │
     │          │    │  findings,   │          │ (Gmail/Graph │
     └──────────┘    │  reports,    │          │  /Resend,    │
                     │  deliveries) │          │  WA Cloud)   │
                     └──────────────┘          └──────────────┘
```

## 2. Tech stack (baseline decisions)

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Frontend | Next.js 14+ (App Router), React 18, TypeScript, Tailwind CSS | Brief-specified; fast UI, SSR optional. |
| Backend | Python 3.11+, FastAPI, Pydantic v2 | Brief-specified; async, typed. |
| ORM | SQLAlchemy 2.0 (async) + Alembic | Migrations for schema evolution. |
| Database | PostgreSQL 16 | Relational metadata, findings, reports, deliveries. |
| Vector store | ChromaDB (persistent, local or container) | Brief-specified; metadata filtering for page refs. |
| Orchestration | LangGraph | Brief-specified; stateful agent graph. |
| MCP | Official Python MCP SDK (`mcp` package) | Brief-specified; tool exposure for delivery. |
| Embeddings | Sentence-Transformers `paraphrase-multilingual-MiniLM-L12-v2` | Multilingual coverage for H. |
| LLM | Provider with fallback (OpenAI → Anthropic → local OSS) | Resilience; configurable. |
| OCR | Tesseract (via `pytesseract`) | Scanned-page fallback. |
| PDF | PyMuPDF (`fitz`) primary, `pdfplumber` for tables | Accurate text + table extraction. |
| Reports | ReportLab | Brief-preferred; precise PDF layout. |
| Infra | Docker + docker-compose; GitHub Actions CI; Vercel (frontend deploy) | Brief + connected Vercel app. |
| Tests | Pytest + HTTPX (backend), React Testing Library + Playwright (e2e) | Brief-specified. |

## 3. Proposed repository layout (target)

```
/home/user/
├── docs/                      # this planning set
├── frontend/                 # Next.js app
│   ├── app/
│   ├── components/
│   ├── lib/ (api client, types)
│   └── ...
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/v1/routers/
│   │   ├── services/ (docproc, ml, rules, rag, llm, report, mcp)
│   │   ├── models/ (SQLAlchemy)
│   │   ├── schemas/ (Pydantic)
│   │   ├── agents/ (LangGraph graph + nodes)
│   │   └── core/ (config, db, security)
│   ├── alembic/
│   ├── tests/
│   └── pyproject.toml
├── docker-compose.yml
├── Dockerfile.frontend
├── Dockerfile.backend
└── .github/workflows/
```

## 4. Data flow (baseline)
1. Browser uploads PDF → FastAPI stores object + creates `documents` row (status `uploaded`).
2. Background job runs Doc Processing → structured extraction → chunking → embeddings → ChromaDB.
3. Hybrid AI engine (ML + rules + RAG + LLM) produces findings → stored in `analysis_findings` + `analysis_reports`.
4. Frontend polls status, then renders overview / pros / cons / questions.
5. Assistant routes follow-up questions through LangGraph → RAG → LLM.
6. User downloads PDF or triggers MCP delivery (email/WhatsApp) with preview + confirmation.

## 5. Cross-cutting concerns (to establish)
- **Config**: pydantic-settings env config; `.env.example` only (no secrets committed).
- **Security**: owner-scoped access; signed/expiring report links; never expose docs via public URLs.
- **Observability**: structured JSON logs; run ids threaded through ML + delivery for traceability.
- **i18n**: locale propagated from upload/settings through extraction, analysis, and report generation.
