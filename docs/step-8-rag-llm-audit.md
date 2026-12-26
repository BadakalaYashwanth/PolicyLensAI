# Step 8 RAG/LLM Audit

## Existing components (verified by inspection)

| Component | State | Reuse plan |
|---|---|---|
| Step 4 extraction (clauses/pages/sections/fields) | Working | Evidence source, unchanged |
| Step 5 ML (labels/entities/restrictions) | Working v1.0.0 | Intent boosting + answer grounding |
| Step 6 hybrid engine + validator + conflicts | Working | Evidence statuses reused for answers |
| Step 6 `DocumentRagRetriever` | **TF-IDF cosine over the document's own clauses** (built in Step 6 because no vector DB existed) | **Extended** to hybrid (TF-IDF + keyword/exact-number + intent boost); same interface |
| ChromaDB / embeddings / Sentence Transformers / LangChain | **Not present** (nothing installed/configured) | Not introduced in Step 8 (no new dependencies); retriever interface is the swap point |
| LLM explainer (`llm_explainer.py`) | TemplateExplainer default + guarded OpenAI-compatible provider (env-gated, numeric-grounding guard, PROMPT_VERSION) | Same provider config/guards reused for assistant answers; deterministic grounded answerer is the default path |
| `POST /documents/{id}/ask` | Step 3 stub returning 501 | Superseded by conversation endpoints (kept harmless; frontend migrates) |
| Frontend `ChatPanel/ChatMessage/SuggestedQuestions` | Step 2 components with mock/501 contract | Rewired to conversation API; evidence refs + follow-ups + persistence added |
| Auth/ownership, job system | Working | Reused; assistant is synchronous (fast deterministic path) with per-user rate limit |

## Missing functionality to implement in Step 8

1. Conversation persistence (conversations + messages tables).
2. Hybrid retrieval (exact amount/percentage/duration matching) on top of TF-IDF.
3. Question-intent detection + deterministic grounded answer composition
   (exact values only from evidence), optional guarded-LLM phrasing when configured.
4. Follow-up context resolution using prior intent (no full-history dumps).
5. Policy-specific follow-up suggestions derived from this document's findings.
6. Prompt-injection defenses (untrusted-evidence fencing, numeric guard,
   input validation, no tool access).
7. Conversation APIs + rate limiting + frontend conversation UI.

## Proposed architecture

```
ChatPanel ──► POST /assistant/conversations/{id}/messages
                │
                ▼
        assistant service
        ├─ resolve follow-up context (last intent)
        ├─ hybrid retrieval (TF-IDF + keyword/exact + intent boost, doc-scoped)
        ├─ intent classification → grounded answer from retrieved clauses/entities
        ├─ conflict check (Step 6 conflicts) → evidence status
        ├─ optional LLM phrasing (guarded; fallback deterministic)
        └─ persist user+assistant messages, return evidence + follow-ups
```

## Dependencies and risks

- **No live LLM provider/keys** in this environment → deterministic answerer
  is the shipped default (`explanation_method="template_assistant"`);
  LLM answers are labeled as such when configured. Never simulated.
- **No embeddings infra** → lexical TF-IDF + keyword hybrid; paraphrase
  recall is limited (documented in evaluation).
- **Prompt injection via PDFs** → deterministic path cannot follow
  instructions by construction; LLM path fences evidence as untrusted and
  applies the numeric-grounding guard; tested with a hostile fixture.
- **Cross-document leakage** → retrieval index built per analysis attempt;
  conversation bound to (document, analysis, owner); other users 404.
