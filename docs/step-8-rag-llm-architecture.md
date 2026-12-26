# Step 8 — RAG and LLM Assistant Architecture

## 1. What was reused (audit outcome)

`docs/step-8-rag-llm-audit.md` established that no ChromaDB, embedding model,
LangChain, or hosted LLM wiring existed. Step 8 therefore **extends** the
existing pieces instead of duplicating them:

| Existing piece | Step 8 reuse |
|---|---|
| `DocumentRagRetriever` (Step 6, TF-IDF over clause texts) | Extended with `hybrid_retrieve()` (below); same index, same document scoping |
| `load_context` / `ClauseContext` (Step 6) | Assistant loads the same structured context (clauses + predictions + fields) |
| Step 6 evidence validator + conflict detector results | Conflict clause ids influence `evidence_status`; validator statuses surface in Step 7 |
| `TemplateExplainer` default + guarded OpenAI-compatible explainer (Step 6) | Optional phrasing layer; same env config and numeric-grounding guard |
| Step 4 extraction (clauses, sections, fields, pages) | Sole evidence source; excerpts are verbatim stored clause text |
| Step 5 entities (WAITING_PERIOD, PERCENTAGE, MONEY, …) | Exact values in answers come from these entity spans, never from generation |
| Frontend `ChatPanel`/`ChatMessage`/`SuggestedQuestions` | Rewired to the conversation API (no new chat UI built) |

No new Python dependencies were added. No vector database was introduced:
retrieval remains lexical TF-IDF (honestly versioned
`tfidf-word1-2-v1`), because there is no embedding infrastructure in this
repository and fabricating one was out of scope. The retriever interface is
the documented swap point if embeddings are adopted later.

## 2. Retrieval (hybrid, document-scoped)

`DocumentRagRetriever.hybrid_retrieve(query, top_k, intent_label)` scores
every clause of the **single owner-scoped analysis** as:

```
score = tfidf_cosine(query, clause)
      + 0.35 * keyword_overlap(query_tokens, clause_tokens)
      + 0.50 if any exact number in the query appears in the clause
      + 0.25 if the clause carries the intent's ML label
```

- Exact-term/amount/percentage/duration matching is the numeric boost:
  a question mentioning `20%` only boosts clauses that literally contain
  `20%`. Semantic similarity alone is never trusted for numeric questions.
- Related-clause expansion: the Step 6 retriever's cross-reference
  resolution (`Clause 4.2` style references) is unchanged and available;
  the assistant additionally surfaces related restriction clauses as
  limitations (e.g. a second waiting-period clause).
- Every hit carries the full Step 8 metadata contract: `document_id`,
  `analysis_id`, `page_number`, `clause_id`, `section_name`,
  `clause_category`, `excerpt` (original text), 
  `embedding_model_version`, `retrieval_score`.
- Hits below score `0.15` are discarded; if none survive, the answer is
  the honest not-found statement (§4) with status `not_found`.

## 3. Answer composition (deterministic by default)

`app/services/assistant.py` composes answers in a fixed order:

1. **Intent classification** — pattern-based over the question
   (`waiting_period`, `co_payment`, `deductible`, `room_rent`, `sub_limit`,
   `exclusion`, `claim`, `coverage`, `sum_insured`, `premium`).
   Field intents (`sum_insured`, `premium`) answer from Step 4 extracted
   fields so the value is the document's own, verbatim.
2. **Follow-up resolution** — short/referential questions ("How long is
   that?") with no detectable intent inherit the **last intent only**
   from stored assistant metadata. The full history is never sent to
   retrieval; context improves the query phrasing, never the evidence.
3. **Retrieval** — hybrid retrieval over that one document's clauses.
4. **Subject-grounding guard** — for `coverage`/`exclusion`/generic
   questions, distinctive question tokens (minus stopwords and generic
   policy vocabulary) must appear in the retrieved evidence. This caught a
   real defect during development: "Does this policy cover dental
   implantation?" previously returned a hospitalization clause; it now
   returns `not_found` with the honest statement.
5. **Direct answer first**, then a simple-language explanation, citing
   exact values from Step 5 entity spans in the cited clauses.
   Conditions/exceptions from related clauses become `limitations`.
6. **Evidence status** — `explicitly_stated` (top clause not
   review-required), `partially_supported` (top clause review-required),
   `conflicting` (a Step 6 conflict involves a cited clause),
   `not_found`. `derived`/`requires_review` remain in the vocabulary for
   future producers. Conflicts are flagged, never resolved by the
   assistant — the user is pointed at the Hybrid Analysis conflicts view.
7. **Optional LLM phrasing** — only when `LLM_API_KEY`, `LLM_BASE_URL`,
   and `LLM_MODEL` are all configured (same settings as Step 6). The
   model may rephrase the deterministic draft; retrieved text is fenced
   as `<policy_evidence untrusted="true">`, and the Step 6
   numeric-grounding guard rejects any rewrite introducing numbers not
   present in the evidence. Any failure silently keeps the deterministic
   draft (`explanation_method` records which path produced the text).

The assistant never states claim approval/rejection, never invents
benefits, exclusions, waiting periods or amounts, and never treats
missing information as coverage or exclusion.

## 4. Conversations

- `assistant_conversations` (migration `d9e0f1a2b3c4`): bound to
  `user_id` + `document_id` + `analysis_id`; created via
  `POST /assistant/conversations` (latest analysis used when none given;
  409 until extraction is `completed`/`review_required` — the assistant
  only reads stored extraction, never raw PDFs).
- `assistant_messages`: role, content, intent, evidence_status, and a
  `metadata_json` blob (explanation, evidence refs, limitations,
  follow-ups, method, model/prompt versions, latency, schema flag,
  retrieval diagnostics). History is loaded from the database on every
  request — conversation context therefore survives navigation/reload.
- Follow-up suggestions are generated server-side from the document's
  actual finding categories (waiting/co-payment/deductible/room-rent/
  sub-limit/exclusion/claim/coverage first), capped at 4 — never generic.
- `DELETE /assistant/conversations/{id}` removes the conversation and its
  messages (owner only); the UI's "Clear conversation" starts a fresh one.

## 5. Frontend

`ChatPanel` lists/creates/loads the conversation for the current document
on mount; sends go through `POST .../messages`. Assistant bubbles render
the direct answer, an evidence-status badge (explicit =
`Explicitly stated in policy`, partial/conflicting/not-found have
distinct badges), the explanation, quoted evidence with
`/documents/{id}/extraction?page=N` deep-links, and limitations.
Chips show backend follow-ups after each answer, else the conversation's
initial policy-specific suggestions. Mock mode (no backend configured)
keeps labelled in-memory sample behaviour so the Step 2 preview still
works; real and mock conversations are never mixed.

## 6. Scope boundaries honoured

No LangGraph (Step 9), no PDF reports (Step 10), no MCP/email/WhatsApp
(Steps 11–13), no multilingual generation (Step 14). The legacy
`POST /documents/{id}/ask` 501 stub is superseded by the conversation API
but left in place (Step 3 contract) — the frontend no longer calls it.
