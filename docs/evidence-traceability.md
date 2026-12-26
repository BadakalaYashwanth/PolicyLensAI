# Evidence Traceability — PolicyLens AI (Step 4)

Every extracted artefact traces back to its source page and wording:

```
Document ─┬─ ExtractedPage      (page_number, original_text, normalized_text,
          │                      extraction_method/status, OCR metadata)
          ├─ ExtractedSection   (title, category, start/end pages)
          ├─ ExtractedClause    (clause_number, page_number, char_start/end,
          │                      original_text, normalized_text, section/page FKs)
          ├─ ExtractedField     (value, original_text = supporting clause,
          │                      page_number, clause_id FK, method, status)
          ├─ ExtractedTable     (page_number, headers, rows, original_text)
          └─ ProcessingLog      (stage, status, safe message, page_number)
```

Rules enforced by construction:
- **Original text is immutable evidence**: cleaning produces a separate
  normalized copy; clause/field `original_text` always originates from the
  extracted page text.
- **No invented references**: page numbers come from the PDF page index
  during extraction; clause char positions are located by search and left
  null when not found.
- **Fields point at their clause** (`clause_id`) and page; a field is only
  created when its supporting clause actually contains the matched text.
- **Missing stays missing**: `not_found` fields have NULL value/page/clause.
- APIs return normalized display text + page numbers; originals remain in
  the DB for later verification steps (RAG/LLM evidence checks in Steps 6–9).
- Ownership: all extraction APIs resolve the document through the
  owner-scoped lookup first (404 for other users), so evidence is never
  exposed cross-account.
