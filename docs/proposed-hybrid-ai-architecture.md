# Proposed Hybrid AI Architecture — PolicyLens AI

> Ten-stage pipeline combining ML classification, a deterministic insurance rule engine, RAG evidence retrieval, and LLM explanation. Nothing is implemented; this is the design to build in Steps 3–9.

## 1. Pipeline overview

```
Insurance PDF
   │
   ▼ (1) Document Validation
   │      - PDF integrity, page count, text-vs-image ratio (OCR needed?), size limits
   ▼ (2) PDF Extraction & OCR
   │      - PyMuPDF text; pdfplumber tables; Tesseract OCR for image-heavy pages
   ▼ (3) Clause Segmentation
   │      - Split into clauses/sections; KEEP page numbers + bounding boxes
   ▼ (4) Structured Information Extraction
   │      - Key policy fields (insurer, product, sum insured, premium, tenure,
   │        waiting periods, co-pay, deductibles, sub-limits, room-rent caps)
   ▼ (5) ML Classification
   │      - Clause type, coverage/benefit/exclusion/restriction/co-pay/deductible,
   │        entity spans, important-condition flag (see ml-model-plan.md)
   ▼ (6) Insurance Rule Engine
   │      - Deterministic rules over extracted + classified data (insurance-analysis-engine-plan.md)
   ▼ (7) RAG Evidence Retrieval
   │      - Embed clause chunks → ChromaDB; retrieve exact excerpts + page refs
   ▼ (8) Evidence Validation
   │      - Attach evidence status + excerpt + page to every finding (evidence-validation-plan.md)
   ▼ (9) LLM Explanation Generation
   │      - Plain-language explanation, simplify jargon, generate Pros/Cons/Questions
   ▼ (10) Pros, Cons & Questions to Ask
          - Assemble into report + UI payload
```

## 2. Stage responsibilities & tech

| # | Stage | Input | Output | Primary tech |
|---|-------|-------|--------|--------------|
| 1 | Document Validation | raw bytes | validation result | `pikepdf`/`pypdf` header check + size policy |
| 2 | Extraction & OCR | PDF pages | page-text + tables | PyMuPDF, pdfplumber, Tesseract |
| 3 | Clause Segmentation | page text | clauses w/ page refs | rule + layout heuristics (numbered headings) |
| 4 | Structured Extraction | clauses | policy field objects | LLM extraction + regex heuristics |
| 5 | ML Classification | clause text | labels + confidence | scikit-learn / HF Transformers |
| 6 | Rule Engine | fields + labels | rule findings | Python rules (see engine plan) |
| 7 | RAG Retrieval | query/finding | excerpts + pages | Sentence-Transformers + ChromaDB |
| 8 | Evidence Validation | candidate finding | validated finding | validator service |
| 9 | LLM Explanation | finding + evidence | natural-language text | LLM w/ citation-required prompt |
| 10 | Assembly | validated findings | Pros/Cons/Questions | orchestrator (LangGraph node) |

## 3. Where LangGraph fits
LangGraph orchestrates stages 5–10 (and the assistant). The graph:
- **State**: `document_id`, `clauses`, `structured_fields`, `classifications`, `rule_findings`, `rag_context`, `validated_findings`, `messages` (conversation).
- **Nodes**: `classify`, `run_rules`, `retrieve_evidence`, `validate_evidence`, `generate_explanations`, `assemble_outputs`, `answer_question`.
- **Edges/conditions**: branch on missing evidence → mark `Not found` / `Requires review`; safety gate rejects unsupported claims before `generate_explanations`.

## 4. Where RAG fits
- Chunks = clauses (from stage 3) with metadata `{document_id, page, section, clause_id, type}`.
- Retrieval supports: (a) evidence for a specific finding; (b) follow-up question answering over the same document.
- **Hard requirement**: returned context carries `page` + `clause_id`; LLM is prompted to quote the excerpt and cite the page. If no clause supports a claim, the system must output `Not found` / `Partially supported`, never invent.

## 5. LLM guardrails (cross-cutting)
- System prompt forbids inventing policy conditions.
- Responses must reference `supporting_excerpt` + `page_number`.
- Confidence scores from ML are **never** presented as proof of policy accuracy (see evidence-validation-plan.md).
- Deterministic rule output is preferred over LLM guess when both exist; LLM used for *explanation*, not *factual assertion*.

## 6. Reuse / build notes (greenfield)
- No existing pipeline to reuse; build each stage as an independent, testable service under `backend/app/services/`.
- Design stage boundaries with clear Pydantic I/O so stages can be unit-tested with fictional policies.
