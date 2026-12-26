# Hybrid Engine Architecture (Step 6)

## Audit outcome (Step 6 §2) — what actually existed

| Component | State before Step 6 | Action |
|---|---|---|
| Step 4 extraction (clauses/fields/pages) | Working, reused unchanged | — |
| Step 5 ML (classification/entities/restrictions) | Working (v1.0.0), reused | — |
| RAG / vector DB | **Did not exist** (no ChromaDB, no embeddings, nothing installed) | Implemented minimal document-scoped TF-IDF retriever (§6 doc) |
| LLM integration | **Did not exist** (no provider, no keys) | Implemented explainer interface: deterministic template default + optional guarded OpenAI-compatible provider |
| `AnalysisFinding` table | Exists (Step 3, pro/con/question) | Left untouched — reserved for Step 7 |
| Job architecture | In-process background jobs | Extended with post-ML hybrid hook |

Nothing missing was silently fabricated: both gaps above are documented
dependencies with safe minimal implementations.

## Data flow

```
ExtractedClause + ClausePrediction + ExtractedField  (Steps 4+5, stored)
        │  load_context()
        ▼
Rule engine (17 deterministic rules, audit-logged)
        │
        ├──► Conflict detection (recorded, never auto-resolved)
        ▼
Evidence validation (excerpt/page/exception checks)
        ▼
Explanation (template default; optional guarded LLM)
        ▼
InsuranceFinding + RuleExecution + AnalysisConflict rows
        ▼
API (/analyses/{id}/…) → technical inspection UI (/documents/{id}/hybrid)
```

## Components (`backend/app/services/insurance_analysis/`)

| File | Responsibility |
|---|---|
| `context.py` | Loads stored clauses/predictions/fields into a typed context; rule helpers |
| `rule_registry.py` | `RuleDef`/`RuleResult` dataclasses + registry |
| `rules/*.py` | One module per §4 rule category (9 categories, 17 rules) |
| `rule_executor.py` | Runs all rules; records matched/not_matched/insufficient audit rows |
| `rag_retriever.py` | Document-scoped TF-IDF retrieval, related clauses, cross-reference resolution, diagnostics |
| `conflict_detector.py` | §11 conflict drafts (waiting values, coverage-vs-exclusion, schedule-vs-clause, co-pay values) |
| `evidence_validator.py` | §7 validation statuses + reasons; exception surfacing |
| `llm_explainer.py` | Template explainer + optional OpenAI-compatible explainer with numeric-grounding guard; `PROMPT_VERSION` |
| `engine.py` | Orchestration + persistence; idempotent per analysis attempt; background-task entry |

## Execution triggers

- **Automatic:** after ML completes inside the extraction job
  (`job_service` hook). Hybrid failure sets `analyses.hybrid_status=failed`
  only — extraction/ML data is never altered.
- **On demand:** `POST /documents/{id}/run-analysis` (202; 409 until
  extraction completes; ensures ML has run first).
- Re-runs replace Step 6 rows **for that analysis attempt only**; other
  attempts and their history are untouched. `analyses.hybrid_status`:
  `not_started | processing | completed | failed`.

## Trust boundaries

- Rules read only stored extraction/prediction rows.
- Validator runs before explanation; `unsupported` findings are stored
  with an explicit insufficient-evidence explanation, never as facts.
- Conflicts are never auto-resolved; involved findings are marked
  `conflicting` + `requires_review`.
- Retrieval is scoped to the single uploaded document by construction.
