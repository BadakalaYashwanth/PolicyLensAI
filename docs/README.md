# PolicyLens AI — Planning Documentation Index

> **Status (Step 3, 2026-12-25): Frontend (Step 2) + FastAPI backend with auth/upload/jobs/database (Step 3) implemented and tested. PDF extraction/ML/RAG/LLM/reports/MCP not yet built (Steps 4–16).** Historical Step 1 status: GREENFIELD BUILD — NOTHING WAS IMPLEMENTED as of Step 1.
> Step 1 was initiated on a completely empty workspace (`/home/user` contained no project files, no git repository, and no `package.json` / `requirements.txt` / `pyproject.toml` / FastAPI / Next.js / LangGraph / ChromaDB artifacts anywhere in the environment). These documents are therefore **planning artifacts for a from-scratch build**, not an audit of existing code. Every "existing" reference in the original brief has been reframed as "to be built". No source code was modified, no dependencies installed, and no models trained — per the strict Step 1 execution rules.

## Step 2 deliverables (frontend)

| Document | Purpose |
|----------|---------|
| `frontend-architecture.md` | Step 2 frontend structure, routes, design system |
| `ui-components.md` | Component catalogue (layout/upload/analysis/assistant/reports) |
| `api-integration.md` | Service layer: mock vs HTTP, missing backend dependencies |
| `development-log.md` | Step-by-step build & test log (41/41 Playwright checks) |

## Step 3 deliverables (backend)

| Document | Purpose |
|----------|---------|
| `backend-workflow.md` | FastAPI structure, upload→job workflow, running locally/Docker |
| `database-schema.md` | 6-table schema, migration, indexes/FKs |
| `api-contracts.md` | All `/api/v1` endpoints, DTOs, error envelope |
| `security-review.md` | Auth/ownership/storage controls + production gaps |
| `testing-results.md` | 21 pytest + migration + 16/16 browser E2E results |

## Step 4 deliverables (PDF processing)

| Document | Purpose |
|----------|---------|
| `pdf-processing-architecture.md` | PyMuPDF pipeline, stages, limits, job integration |
| `ocr-implementation.md` | Tesseract choice, scanned detection, sandbox gap |
| `insurance-clause-segmentation.md` | Section/clause heuristics + limitations |
| `information-extraction-schema.md` | 36-field catalogue, evidence/status rules |
| `evidence-traceability.md` | Page/clause/field traceability model |
| `pdf-processing-test-results.md` | Synthetic dataset, measured accuracy, defects fixed |

## Step 5 deliverables (ML foundation)

| Document | Purpose |
|----------|---------|
| `ml-architecture.md` | Inference stack, tasks A/B/C, trust model, auto-run hook |
| `ml-dataset-documentation.md` | Fictional dataset provenance, splits, augmentation, validation |
| `ml-annotation-guidelines.md` | 15-label + 10-entity annotation contract |
| `ml-training-process.md` | Candidates, selection protocol, artifact/versioning |
| `ml-evaluation-results.md` | Held-out test metrics, calibration, review threshold |
| `ml-inference-api.md` | 5 ML endpoints, status semantics, UI route |
| `ml-model-limitations.md` | Honest limits (synthetic data, recall, typing, ops) |

## Step 6 deliverables (hybrid analysis engine)

| Document | Purpose |
|----------|---------|
| `hybrid-engine-architecture.md` | Audit outcome, data flow, components, triggers |
| `insurance-rule-engine.md` | 17 rules, statuses, scope discipline |
| `rag-evidence-retrieval.md` | Document-scoped TF-IDF retriever + honest gap note |
| `evidence-validation.md` | Validation checks/statuses + measured rates |
| `llm-grounding-strategy.md` | Template default + guarded optional LLM |
| `finding-schema.md` | insurance_findings / rule_executions / conflicts tables |
| `conflict-detection.md` | 4 conflict detectors, never auto-resolved |
| `hybrid-engine-evaluation.md` | Measured fixture/component results |

## Step 7 deliverables (Pros / Cons / Questions)

| Document | Purpose |
|----------|---------|
| `pros-generation.md` | Pro inclusion + condition display rules |
| `cons-generation.md` | Con wording discipline, missing≠con |
| `questions-to-ask-generation.md` | Question generators per finding type |
| `finding-prioritization.md` | Transparent priority matrix |
| `finding-validation.md` | Status mapping + pre-display checks |
| `analysis-dashboard.md` | Main UI composition + evidence navigation |
| `finding-feedback.md` | Feedback UX/API/storage |
| `step-7-test-results.md` | Measured test/E2E results |

## Step 8 deliverables (RAG / LLM assistant)

| Document | Purpose |
|----------|---------|
| `step-8-rag-llm-audit.md` | Existing-component audit + proposed architecture |
| `step-8-rag-llm-architecture.md` | Hybrid retrieval, grounded answer composition, conversations |
| `step-8-api-documentation.md` | Assistant conversation/message endpoints + response contract |
| `step-8-security.md` | Ownership, prompt-injection fencing, rate limiting, logging |
| `step-8-evaluation-report.md` | 14 scenarios + measured metrics (precision/recall/groundedness/latency) |

## Connected services (as of Step 1)
- **Vercel**: turned on during Step 1. Candidate deployment target for the Next.js frontend (see `implementation-roadmap.md`, Step 16). No credentials were configured and no deployments were made.

## Document map

| Document | Purpose |
|----------|---------|
| `existing-system-audit.md` | Honest statement of the greenfield state + what must be built per audit area (A–I). |
| `current-architecture.md` | The baseline (to-be-established) architecture and tech stack. |
| `product-workflow.md` | End-to-end user workflow mapping the 9 product features. |
| `proposed-hybrid-ai-architecture.md` | The 10-stage hybrid ML + Rule + RAG + LLM pipeline. |
| `ml-model-plan.md` | 10 ML capabilities: I/O, models, data, metrics, confidence, limits. |
| `insurance-analysis-engine-plan.md` | Deterministic rule engine for coverage/exclusions/waiting periods/etc. |
| `evidence-validation-plan.md` | Shared Finding schema + evidence-status state machine. |
| `report-generation-plan.md` | PDF report service design (ReportLab). |
| `mcp-email-integration-plan.md` | `send_policy_report_email` MCP tool design. |
| `mcp-whatsapp-integration-plan.md` | `send_policy_report_whatsapp` MCP tool design. |
| `database-change-plan.md` | Baseline schema for documents, policies, findings, reports, deliveries, ML runs, evaluations. |
| `ui-redesign-plan.md` | Simple, wireframe-driven UI: screens, components, states, preview+confirm. |
| `evaluation-strategy.md` | ML / Insurance / RAG / LLM / MCP evaluation (no fabricated metrics). |
| `implementation-roadmap.md` | Repository-specific 16-step roadmap with objectives, reuse, deps, risks. |

## How to read these docs
- **"Implemented"** is empty for every component.
- **"Missing"** = must be built from scratch.
- Where the brief referenced "reuse existing X", the doc instead says "establish X as part of the baseline".
- All proposed file paths are **target paths for the build**, not references to existing files.
