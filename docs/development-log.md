# Development Log — PolicyLens AI

## Step 1 — Repository audit & architecture planning (2026-12-25)
- Inspected workspace: **empty** (no repo, no code). User chose greenfield planning.
- Produced 15 planning docs in `docs/` (audit, architectures, ML/insurance/evidence/
  report/MCP/database/UI/evaluation plans, 16-step roadmap). **No code written.**

## Step 2 — Simplified frontend UI (2026-12-25)
### Inspection first
- Re-confirmed workspace contents (`docs/` only); Node v20.20.2 / npm 10.8.2.
- No existing frontend to reuse → scaffolded Next.js 14.2.21 + React 18 + TS +
  Lucide in `frontend/` per Step 1 baseline. No backend touched (none exists).

### Built
- **Layout**: collapsible sidebar (drawer on mobile) + compact header; language
  selectors (10 languages, UI-ready; generation arrives Step 14); guest profile
  (auth arrives Step 3).
- **Dashboard `/`**: drag-and-drop/browse PDF upload with extension/MIME/size
  validation (env-driven limit), file preview + remove, 5-stage processing screen
  (mock-labelled, no fake percentages, retry on failure), recent analyses table.
- **Results `/analysis/[id]`**: Policy Overview (honest "Not found…" values),
  Pros ("What is good about this policy?"), Cons ("What should you be careful
  about?"), Questions to Ask with Copy / Copy All, expandable evidence
  (clause + page + document + status), assistant chat with suggested questions,
  Report Actions.
- **Report actions**: Download PDF disabled with explanation (Step 10); Email and
  WhatsApp preview modals with validation + **explicit confirmation that sends
  nothing** in this stage (Steps 12–13).
- **My Policies `/policies`**: search, status filter, date sort, delete with
  in-row confirmation (mock-backed).
- **Analysis History `/history`**: run records + report availability; kept distinct
  from Policies (document management vs run history).
- **Service layer**: `PolicyLensApi` interface with separate Mock (default) and
  HTTP (Step 3-ready) implementations; fictional sample data in `lib/mock-data.ts`,
  labelled everywhere it appears.

### Testing (Playwright, `screenshots/run_checks.py`)
- **41/41 automated checks passed**: dashboard render, invalid-file and oversized
  rejection, valid upload → processing → results flow, evidence expansion, copy
  buttons, assistant mock reply, disabled download, email/WhatsApp validation +
  not-sent notices + Escape close, policies search/empty/delete-confirm, history,
  sidebar navigation, mobile drawer, and no horizontal overflow at
  375/390/768/1920px. (One real bug found & fixed during testing: mobile header
  overflow → responsive header CSS.)
- `tsc --noEmit` ✅ · `next lint` ✅ (no warnings) · `next build` ✅ (4 routes).
- 12 screenshots in `screenshots/` (dashboard, processing, analysis, evidence,
  assistant, email modal, WhatsApp notice, policies, history, mobile ×3).

### Known limitations (by design, tracked to later steps)
- Mock service only — no real upload/analysis until Step 3–4 backend.
- Download PDF disabled until Step 10; Email/WhatsApp sends nothing until Steps 12–13.
- Language selectors are placeholders until Step 14; Settings/Help/sign-in await backend.
- Assistant answers are canned mock replies until Steps 8–9 (RAG + LangGraph).

## Step 3 — Backend workflow & database integration (2026-12-25)
### Inspection first
- No backend existed (only `frontend/` + `docs/`); no PostgreSQL *server* or Docker
  in sandbox (PG client only) → production targets PostgreSQL via asyncpg +
  `docker-compose.yml`; local dev/tests verified on SQLite fallback (documented).

### Built (`backend/`, FastAPI + SQLAlchemy async + Alembic)
- Auth: register/login/me (PBKDF2 + JWT), ownership-scoped everything (404-not-403).
- Upload: server-side extension/MIME/signature/size/empty/duplicate validation,
  private storage with generated keys, metadata rows; analyse → Analysis+Job rows
  → in-process background workflow (queued→processing→completed, **no extraction
  yet**); status/detail/history/job/result APIs; report foundation (ownership-checked
  501s); ask stub 501. Initial Alembic migration (6 tables) upgrade/downgrade verified.
- Frontend wired to the real API: JWT storage + `/login` page, upload→analyse→poll
  (1.5s), real states everywhere, honest pipeline-pending analysis page; mock kept
  separate and default-off when `NEXT_PUBLIC_API_BASE_URL=/api/v1` (Next proxy).

### Testing
- Backend pytest **21 passed** (upload matrix, auth, ownership, pagination/search,
  workflow polling, DB constraints). Migration up/down/up verified.
- Browser E2E vs real backend **16/16 passed** (`screenshots/run_step3_checks.py`,
  screenshots 13–17). One real bug found+fixed: failed uploads stranded the
  processing screen → now shows the backend's safe error in the upload card.
- Frontend `tsc`/`lint`/`build` ✅. See `docs/testing-results.md`.

### Known limitations
- Live PostgreSQL upgrade not yet executed (no server in sandbox) — run via
  `docker compose up` on a real host; dev JWT secret/compose password are placeholders.
- Analysis content empty by design (`pipeline_pending`) until Step 4 PDF pipeline.
- No DELETE endpoint yet (UI surfaces honest error); assistant/reports remain
  501 stubs until Steps 8–10; in-process jobs → durable queue before Steps 4–9.

## Step 4 — Insurance PDF processing & information extraction (2026-12-25)
### Inspection first
- Reused Step 3 upload/storage/auth/job architecture unchanged at the boundary;
  no PDF/OCR code existed. No Tesseract binary in sandbox (non-root; apt locked)
  → OCR implemented fully, degrades to `needs_ocr`/`review_required` here;
  production Dockerfile installs `tesseract-ocr`.

### Built
- Pipeline package `services/document_processing/` (PyMuPDF chosen): validator
  (encrypted/corrupt/page-limit safe failures), page extraction with reading
  order, scanned detection + Tesseract OCR service, meaning-preserving cleaner
  (originals retained), section detection (16 categories), clause segmentation
  (never splits sentences; negation intact), table extraction (ragged →
  needs_review), deterministic field extraction (36 core fields; missing =
  explicit `not_found`). Granular stage logs + timeout; reprocess = new attempt.
- DB: migration `f4de27186301` (6 extraction/log tables + `analyses.extraction_status`,
  server_default backfilled; verified upgrade/downgrade + populated-DB safety).
- APIs: pages/extracted-text, sections, clauses, extracted-fields, tables,
  processing-status, reprocess (all owner-scoped). Overview now populated from
  real extracted fields; `pipeline_pending` clears on completion.
- Frontend: extraction review page (`/documents/[id]/extraction`) with fields
  table (Not-found explicit), page tabs, sections, clause filter, tables, stage
  logs, reprocess; links from Policies and Analysis pages.

### Testing (see docs/pdf-processing-test-results.md)
- Backend pytest **29 passed** (21 prior + 8 new). Synthetic ground truth:
  field accuracy/precision/recall/page-reference all **1.00 (11/11)** on the
  clean synthetic set (not a claim about real-world PDFs). Scanned page →
  `needs_ocr` (no binary); corrupt/encrypted fail safely.
- Browser E2E **16/16** (screenshots 18–22). Bugs found+fixed: label-lines
  swallowed as headings; bare-"Insurer" mis-capture; waiting-period crash +
  SQLite lock wedge; build/dev `.next` corruption (restart).

### Known limitations
- OCR unmeasured end-to-end until Tesseract exists on the host (Docker image has it).
- Heuristic sections/clauses/fields tuned on synthetic layouts; cross-page
  clauses split per page; table→field promotion intentionally not done.
- Pros/Cons still empty by design (Steps 6–7); ML classification is Step 5.

## Step 5 — ML foundation (clause classification, entities, restrictions)

### What was built
- ML package `backend/ml/` (datasets, preprocessing, training, evaluation,
  inference, models, scripts, configs). No Step 4 code rebuilt; ML consumes
  extracted clauses only.
- Dataset: 838 hand-authored **fictional synthetic** clauses, 14 fictional
  source documents, document-level train/validation/test split (489/108/241),
  552 gold entity spans (from generator slot knowledge, not the runtime
  extractor), combinatorial wrappers + discard-and-redraw dedup
  (0 duplicates, validator-verified). Test docs include unseen phrasings.
- Models: TF-IDF (word 1–2g + char_wb 3–5g) One-vs-Rest Logistic Regression
  vs calibrated Linear SVM — tied on validation (macro-F1 0.9895); LogReg
  selected and refit on train+validation as `insurance-clause-classifier`
  **v1.0.0**. Transformer evaluated-and-rejected with documented rationale
  (small templated data; multi-GB torch footprint). Validation ECE 0.0248;
  review threshold 0.30 derived from validation only.
- Entities: deterministic regex/context extractor, exact spans, 10 types.
- Restriction detection: identification only (matched labels/entities as
  evidence; no score, no Pros/Cons).
- DB: migration `a1b2c3d4e5f6` (`clause_predictions` + `analyses.ml_status`),
  verified upgrade/downgrade/re-upgrade with data preserved.
- APIs: `GET ml-results`, `GET clause-predictions`, `GET extracted-entities`,
  `POST run-ml-analysis` (202), `GET /models` — all owner-scoped; predictions
  never overwrite `original_text`; graceful `unavailable` degradation.
- ML auto-runs after successful extraction (failure only sets `ml_status`).
- Frontend: clause-inspection page `/documents/[id]/ml` (disclaimer,
  filters, highlights, restriction badges, low-confidence closest-match);
  mock mode shows clearly labeled sample data only.

### Testing (see docs/ml-evaluation-results.md)
- Backend pytest **41 passed** (29 prior + 12 ML). Browser E2E **13/13**
  (screenshots 23–26).
- Held-out test (unseen phrasings): classification macro-F1 **0.8669** /
  micro **0.8739**; critical-label precision 1.000, recall: exclusion 0.875,
  waiting_period 0.810, co_payment 0.688, deductible 0.647. Entities exact
  span+type F1 **0.745** (exact-span-only 0.810); weakest: MONEY typing.
- Fixed during development: 472→0 duplicate texts (wrappers + global
  discard-and-redraw); money trailing-comma spans; AGE span boundaries;
  multiword disease lexicon; no-label clauses now surface `top_candidate`
  + review flag.

### Known limitations
- Synthetic templated data only — real-world accuracy unknown (see
  docs/ml-model-limitations.md). Pros/Cons remain Step 7; no RAG/LLM yet.

## Step 6 — Hybrid insurance analysis engine

### Audit outcome
- Step 4 extraction + Step 5 ML reused unchanged. RAG/vector DB and LLM
  integration **did not exist** (audit-verified) → implemented minimal safe
  versions, documented as dependencies (docs/rag-evidence-retrieval.md,
  docs/llm-grounding-strategy.md). Step 3 `analysis_findings` untouched
  (reserved for Step 7 Pros/Cons).

### What was built
- Package `app/services/insurance_analysis/`: context loader, rule registry
  + executor, 17 deterministic rules in 9 categories (coverage, exclusion,
  3× waiting-period scopes, co-payment, deductible, room rent, sub-limit,
  2× claim, 6× missing-information), document-scoped TF-IDF RAG retriever
  (related clauses + Clause X.Y cross-references + diagnostics), evidence
  validator (verified/partial/unsupported/conflicting/review statuses with
  reasons), conflict detector (4 types, recorded never resolved),
  explainer (deterministic template default; optional OpenAI-compatible
  provider with JSON-schema + numeric-grounding guard, prompt
  `step6-hybrid-v1`), engine orchestration (idempotent per attempt).
- DB migration `b7c8d9e0f1a2`: `insurance_findings`, `rule_executions`,
  `analysis_conflicts`, `analyses.hybrid_status` (verified up/down/up).
- APIs: `POST /documents/{id}/run-analysis` (202), `GET
  /analyses/{id}/{status,summary,findings,evidence,conflicts}` — all
  owner-scoped. Status payloads gained additive `analysis_id/ml_status/
  hybrid_status`. Hybrid auto-runs after ML in the extraction job.
- Frontend: technical inspection page `/documents/[id]/hybrid` (engine
  status, overview, conflicts, filterable findings with evidence badges);
  mock mode = labeled samples only. No final Pros/Cons (Step 7).

### Testing (see docs/hybrid-engine-evaluation.md)
- pytest **58 passed** (41 prior + 17 hybrid). Browser E2E **16/16**
  (screenshots 27–29).
- Fixtures: rich policy (all slot values found, 0 unsupported), conflict
  policy (both conflict types detected), thin policy (honest not-found
  gaps). Aggregate over fixtures: evidence support 56/60 verified,
  unsupported 0/101, review rate 44.6% (missing-info dominated).

### Known limitations
- Inherits Step 4/5 limits; TF-IDF retrieval is lexical; LLM path
  guard-tested with mocks only (no live provider configured).

## Step 7 — Pros, Cons and Questions to Ask

### What was built
- Presentation builder (`app/services/presentation.py`): maps Step 6
  InsuranceFindings into Step 3 `analysis_findings` (kind pro/con/
  question) — no duplicate storage. Runs inside the hybrid engine
  (savepoint-isolated) and lazily on GET for pre-Step-7 attempts.
- Pros: coverage/benefit only, conditions (related restrictions) shown
  alongside. Cons: 8 restriction categories with careful potential-impact
  wording; missing info never a con; unsupported excluded entirely.
  Questions: only from real findings (scope clarifications, missing info,
  conflicts, low-confidence), deduplicated, priority-tagged.
- Transparent priority matrix (category × validation × stated value);
  ML confidence never used as impact. Reasons stored per finding.
- APIs: GET /analyses/{id}/pros|cons|questions|overview,
  GET /analyses/{id}/findings/{fid}[/evidence], POST+GET feedback.
  Migration `c8d9e0f1a2b3` adds only `finding_feedback`.
- Frontend: Step 2 analysis page wired to real data + priority/validation
  badges, feedback row (5 types), evidence deep-link
  (`/documents/{id}/extraction?page=N` preselects the tab), question
  priority badges. Copy one/all retained. Multilingual-ready schemas.

### Testing (see docs/step-7-test-results.md)
- pytest **64 passed** (6 new Step 7; 2 older boundary assertions updated
  to the evidence-backed contract). Browser E2E **16/16** (screenshots 30–33).
- Bugs caught: presentation insert missed NOT NULL document_id (fixed +
  savepoint hardening); duplicate exclusion questions (dedup added).

### Known limitations
- Inherits Step 4/5/6 limits; questions are template-based (LLM path from
  Step 6 not used for question phrasing); evidence navigation is
  page-level (no in-PDF highlight); feedback stored, not yet reviewed
  operationally.

## Step 8 — RAG and LLM assistant integration (2026-12-25)

- Audit (`docs/step-8-rag-llm-audit.md`): no Chroma/embeddings/LangChain
  existed; extended the Step 6 TF-IDF retriever with `hybrid_retrieve`
  (TF-IDF + keyword overlap + exact-number boost + intent-label boost,
  full Step 8 chunk metadata) and reused the guarded Step 6 explainer
  config for optional phrasing. No new dependencies.
- Assistant service (`app/services/assistant.py`): intent classification,
  last-intent-only follow-up resolution, deterministic grounded answers
  from clauses/entities/fields, subject-grounding guard (caught a real
  "dental implantation" false-coverage defect during development),
  conflict surfacing, policy-specific follow-ups, 30/min rate limit,
  prompt-injection fencing for the optional LLM path (off by default —
  no live provider in this environment).
- APIs: `POST|GET /assistant/conversations`,
  `GET|DELETE /assistant/conversations/{id}`,
  `POST .../{id}/messages`; migration `d9e0f1a2b3c4` (conversations +
  messages; verified up/down/up on a copy, 9 analyses preserved).
- Frontend: `ChatPanel` rewired to persisted conversations (loads latest
  or creates on mount; survives reload), evidence-status badges, quoted
  evidence with extraction `?page=N` deep-links, backend follow-up chips,
  clear = delete+recreate. Mock mode retained (labelled sample data).
- Testing (see `docs/step-8-evaluation-report.md`): pytest **70 passed**
  (6 new Step 8; one Step 4 OCR test flaked once under load, passed on
  re-run). Browser E2E **15/15** (screenshots 34–36). Measured on the
  rich fixture: precision@5 0.8056, recall@5 1.0, citation validity 1.0,
  groundedness 1.0, unsupported rate 0.0, exact-numerical 7/7, schema
  success 1.0, latency mean 54 ms / p95 66 ms.

### Known limitations
- Lexical (TF-IDF) retrieval only — no embeddings infra exists; recall
  risk on heavily paraphrased real policies is mitigated by the honest
  `not_found` path, not by guessing. Optional LLM phrasing unexercised
  live (no provider keys here); deterministic path is the measured one.
- Rate limit is in-process; single-instance assumption documented.
