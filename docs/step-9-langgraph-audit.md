# Step 9 — LangGraph Audit

## 1. Current architecture (Steps 3–8, verified in code)

```
Upload ─► Analysis + AnalysisJob (queued)
            │
            └─► job_service.process_analysis_job (background task)
                  ├─ run_pipeline        Step 4 extraction (PyMuPDF→clauses/sections/fields)
                  ├─ run_ml_analysis     Step 5 ML (TF-IDF model v1.0.0, entities, restrictions)
                  └─ run_hybrid_analysis Step 6 engine:
                       rules (17) → RAG retrieval (TF-IDF) → evidence validator
                       → explainer (template default / guarded LLM) → conflicts
                       → presentation builder (Step 7 Pros/Cons/Questions)
Assistant (Step 8): POST /assistant/conversations/{id}/messages
  → assistant.answer_question: resolve follow-up → hybrid_retrieve →
    subject guard → compose → persist (assistant_messages)
```

Key properties discovered:

- **Stage functions are separable and failure-isolated**: `run_pipeline`
  returns a `PipelineOutcome` (never raises); `run_ml_analysis` never
  raises (degrades to `ml_status=failed/unavailable`); `run_hybrid_analysis`
  raises on engine failure (caller maps to `hybrid_status=failed`).
- **All stages are retry-safe**: pipeline, ML service, hybrid engine and
  presentation builder all delete-then-rewrite rows per analysis
  (verified: pipeline.py:82, ml_service.py:65, engine.py:50-52,
  presentation.py:224). Re-running a stage cannot duplicate results.
- Hybrid engine phases (rules/RAG/validation/explanation/conflicts) are
  interleaved per-rule inside `run_hybrid_analysis` — there are no
  exported per-phase functions. Decomposing the engine would distort
  the proven Step 6 design, so the graph treats the engine as one node
  and adds a separate **verification node** over its stored artifacts.
- The assistant composes answers in one `answer_question` function;
  retrieval+guard and composition are separable with a behaviour-
  preserving refactor (Step 8 tests are the safety net).

## 2. Existing agent-related components

| Component | State |
|---|---|
| LangGraph / LangChain | **Absent** — installed for Step 9 (`langgraph 1.3.6`, `langgraph-checkpoint 4.4.2`, `langchain-core`) |
| Orchestration | Ad-hoc: `job_service._execute_job` chains stages imperatively, no conditional skipping, no checkpointing, no resumability |
| State | Implicit in DB rows (`extraction_status`, `ml_status`, `hybrid_status`, job status); no typed run state |
| Retries | None (one attempt; failure = status flags) |
| Observability | Logger lines (`job.*`, `ml.*`, `hybrid.*`, `assistant.*`); no per-run node timings |
| Conversation memory | Step 8 DB messages + last-intent resolution (reused as-is) |

## 3. Missing orchestration functionality

1. A typed, checkpointable graph state (IDs/refs, not duplicated text).
2. Conditional routing: skip completed stages; completed analysis →
   return existing results; question intents → retrieval only.
3. Checkpoint persistence in the **existing** database (no new DB
   technology) with per-user thread isolation and safe resume.
4. Per-node retry policy (transient only), structured node events with
   durations/retry counts, and run records (`agent_runs`).
5. Graph-driven endpoints (`/agent/analyze`, run status, resume,
   graph-backed assistant messages) without exposing internal state.
6. Frontend stage display driven by real run events (no fake progress).

## 4. Proposed graph architecture

Two compiled `StateGraph`s share one typed state and one checkpointer:

- **Analysis graph**: `validate_access → check_status ⇢` conditional:
  `extract_document` (only if extraction incomplete) → `ml_analysis`
  (only if ML incomplete) → `hybrid_analysis` (only if hybrid
  incomplete) → `presentation` (only if rows absent) →
  `verify_results` (evidence gate) → `persist_run` → `final_response`.
  If everything is complete: `load_existing → persist_run` (reuse path,
  zero reprocessing). Any node failure → `error_handler`.
- **Assistant graph**: `validate_access → load_conversation →
  retrieve_evidence → validate_evidence → compose_answer →
  persist_messages → final_response`; errors → `error_handler`.

Nodes call existing services only; the graph adds routing, retries,
events, checkpointing and persistence of the *run record*.

## 5. State management design

`AgentState` (TypedDict, append-reducers for `errors`/`warnings`/
`node_events`): ids (`user_id`, `document_id`, `analysis_id`, `job_id`,
`run_id`, `conversation_id`), `request_type`, statuses, **summaries**
not payloads (ML model version + counts, engine counts), evidence
*references* (clause ids/pages — excerpts re-read from DB at compose
time), conversation context (last intent + count, not history),
`current_stage`, `final_status`, `reused_existing`. Internal state is
never serialised to API responses; endpoints return a safe run view.

## 6. Failure handling strategy

- Per-node wrapper: timing + event recording; retries (max 3 attempts,
  backoff) **only** for transient errors (DB locks, timeouts);
  permanent/domain failures → structured error in state → conditional
  edge to `error_handler` → run `failed` with a safe message.
- Domain failures returned by services (extraction `PipelineOutcome`
  failure) are not exceptions — nodes translate them to state errors.
- ML failure is a *warning* (existing Step 5 degrade semantics): hybrid
  proceeds without predictions. LLM failure falls back to template
  explanations inside the existing explainer (Step 6 semantics).
- If retrieval/validation fails, **no verified answer is produced** —
  the assistant graph ends in `error_handler` (no fabricated fallback).
- Idempotency: stage replace-semantics + run dedupe (one active run per
  user+document) + checkpoint resume instead of blind re-execution.

## 7. Security considerations

- Thread ids are namespaced `user:{user_id}:…`; every `/agent` endpoint
  re-checks ownership (404 for others) — checkpoints are never reachable
  cross-user even if ids are guessed.
- Nodes re-validate access (defence in depth; a checkpoint resumed by
  the wrong user still fails `validate_access` semantics at run level
  because the run row itself is owner-checked before resume).
- Retrieved policy text stays untrusted data (Step 8 fencing unchanged);
  the graph adds no tools and no autonomous decisions — no coverage or
  claim-outcome guarantees anywhere.
- Logs/events contain ids, stages, durations, statuses — never question
  text, excerpts, keys, or tokens. Error messages to users are the
  existing safe ApiError vocabulary.
- Checkpoint retention: thread checkpoints are pruned when a run reaches
  terminal `completed` (run record + events retained as audit); failed/
  interrupted threads are kept for resume.
