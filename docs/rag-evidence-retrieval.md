# RAG Evidence Retrieval (Step 6 §6)

## Honest starting point

No vector database or embedding infrastructure existed in this repository
(audit: no ChromaDB/sentence-transformers installed, no vector store
configured, no embedding code). Per §2, this step implements the minimum
safe retriever and documents the gap instead of fabricating one.

## Implementation (`insurance_analysis/rag_retriever.py`)

`DocumentRagRetriever` indexes **only the current document's extracted
clauses** (TF-IDF word 1–2 grams, cosine similarity; scikit-learn is
already a project dependency). Document-level filtering is by
construction: other documents' clauses are never in the index, so
unrelated-document leakage is impossible. General internet knowledge can
never become evidence.

Capabilities used by the engine:

- `related(clause_id)` — most similar other clauses (used to surface
  exception/limitation clauses qualifying a finding).
- `resolve_cross_references(clause)` — resolves "Clause 4.2" mentions to
  the stored clause with that `clause_number`.
- `retrieve(query)` — ranked clauses for a text query (diagnostics kept).
- `diagnostics()` — `{documents_searched: 1, clauses_indexed: N,
  method: "tfidf_cosine_document_scoped"}` stored in finding metadata.

Every hit preserves `clause_id`, `page_number`, original excerpt, and the
ranking score. Scores are used only for ordering/surfacing; the evidence
validator never treats similarity as proof (§6/§7 requirement).

## Limitations and upgrade path

- TF-IDF lexical similarity misses paraphrases that embeddings would
  catch. Retrieval is used conservatively (exception surfacing +
  cross-references), never as the sole basis for a finding — findings
  originate from rules over stored predictions/entities.
- Upgrade path: implement the same three methods over an embedding index
  (e.g. ChromaDB + sentence-transformers) when that infrastructure is
  approved/installed; engine and API contracts do not change.
- No retrieval ⇒ validator reports it ("related exception… retrieved" or
  silence), and insufficient evidence is stated rather than papered over.
