# Step 8 — Assistant API Documentation

Base path: `/api/v1`. All endpoints require a Bearer JWT and are
owner-scoped: another user's conversation/document returns **404**
(never 403), so existence is not leaked. Router: `app/api/routes/assistant.py`.

## Endpoints

| Endpoint | Description |
|---|---|
| `POST /assistant/conversations` | Create a conversation bound to owner+document+analysis. Body: `{document_id, analysis_id?}`. 201 with `initial_suggestions` (policy-specific, from this document's finding categories). 409 `extraction_not_ready` until extraction completes. 404 if document/analysis not owned. |
| `GET /assistant/conversations?page&page_size&document_id` | List own conversations, newest first. |
| `GET /assistant/conversations/{id}` | Conversation + full ordered message history (with explanation, evidence, limitations, follow-ups per assistant message). |
| `POST /assistant/conversations/{id}/messages` | Ask a question. Body: `{content}` (1–1000 chars after sanitisation). Returns `{user_message, assistant_message}`. |
| `DELETE /assistant/conversations/{id}` | Delete conversation and its messages. 204. |

## Response shape (assistant message)

```json
{
  "id": "…", "conversation_id": "…", "role": "assistant",
  "content": "The policy states a waiting period of 30 days. For pre-existing diseases, …",
  "intent": "waiting_period",
  "evidence_status": "explicitly_stated",
  "explanation": "During a waiting period the policy generally does not pay …",
  "evidence": [
    {"clause_id": "…", "page_number": 1, "excerpt": "2. The initial waiting period is 30 days …",
     "section_name": "Preamble / Unclassified", "clause_category": "waiting_period",
     "retrieval_score": 0.83, "embedding_model_version": "tfidf-word1-2-v1"}
  ],
  "limitations": ["Related condition (page 1): 3. Pre-existing diseases …"],
  "follow_up_suggestions": ["What are the waiting periods?", "…"],
  "explanation_method": "template_assistant",
  "model_version": "1.0.0",
  "created_at": "…"
}
```

`evidence_status` ∈ `explicitly_stated | derived | partially_supported |
not_found | conflicting | requires_review`. When evidence is insufficient,
`content` is exactly: *"I could not find sufficient information in the
uploaded policy document to confirm this. Please check with the insurance
provider."*_field-based evidence (sum insured / premium) has
`clause_id: null` and the extracted field's page/excerpt.

## Errors (consistent envelope)

| Status | Code | When |
|---|---|---|
| 401 | `unauthorized` | Missing/invalid token |
| 404 | `not_found` | Conversation/document/analysis not owned or absent |
| 409 | `extraction_not_ready` | Conversation created before extraction finished |
| 422 | `validation_error` | Empty/oversized question, invalid body |
| 429 | `rate_limited` | >30 questions/minute/user |

## Guarantees

- Answers use only clauses/fields of the conversation's own document
  (retrieval is constructed over one analysis's stored clauses).
- Every factual answer carries `evidence` refs (verbatim excerpts +
  page numbers) or an explicit `not_found` status.
- Numeric values come from Step 5 entity spans in cited clauses or
  Step 4 fields — never from free generation. The optional LLM phrasing
  path is numeric-guard validated (Step 6 guard) and falls back to the
  deterministic draft on any violation.
- Logs contain ids/intent/status/latency only — never question or
  policy text.

Details: `step-8-rag-llm-architecture.md`, `step-8-security.md`,
`step-8-evaluation-report.md`.
