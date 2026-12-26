# PDF Processing Architecture — PolicyLens AI (Step 4)

## Library selection: PyMuPDF (primary)
| Candidate | Assessment |
|---|---|
| **PyMuPDF** ✅ chosen | One library covers native text (reading-order sorted), vector table detection, page rendering for OCR, encryption detection. Fast, maintained, pip-installable. |
| pdfplumber | Good tables, but text/order weaker and slower; adds a second engine for no gain in Step 4. |
| pypdf | Text extraction only; no rendering/tables. |

Installed: `PyMuPDF>=1.24`, `pytesseract`, `Pillow` (see `backend/requirements.txt`).

## Pipeline (services/document_processing/)
```
pipeline.py            orchestrator: stages, logs, persistence, overview mapping
├─ pdf_validator.py    open/signature/readability/encryption/page-count limits
├─ page_processor.py   per-page: native → scanned detection → OCR fallback → clean
│   ├─ pdf_extractor.py   native text per page (page_ref preserved)
│   ├─ ocr_service.py     Tesseract via pytesseract (see ocr-implementation.md)
│   └─ text_cleaner.py    normalize whitespace/hyphens only; originals kept
├─ section_detector.py heading heuristics → 16 insurance categories
├─ clause_segmenter.py numbered/bullet/paragraph clauses, intact sentences
├─ table_extractor.py  find_tables → headers/rows + needs_review flag
└─ information_extractor.py deterministic label/regex fields with evidence
```
Sync CPU work (PyMuPDF/OCR) runs via `asyncio.to_thread`; DB persistence is async.
Timeout: `PROCESSING_TIMEOUT_SECONDS` (default 300) → safe `processing_timeout` failure.

## Job integration (Step 3 architecture reused)
`POST /documents/{id}/analyse` (or `/reprocess`) creates Analysis+Job →
BackgroundTasks `process_analysis_job` → `pipeline.run_pipeline`.
Granular stages are recorded as `processing_logs` rows
(validating → extracting_text → performing_ocr → cleaning_text →
detecting_sections → segmenting_clauses → extracting_fields →
saving_results → completed|failed|review_required) and surfaced via
`GET /documents/{id}/status` (`processing_stage`) and
`GET /documents/{id}/processing-status` (full log). A mid-pipeline commit
publishes stage logs so polling clients observe real progress.
Reprocess creates a **new** analysis attempt (prior results preserved);
concurrent runs are rejected (409) while queued/processing; re-running the
same analysis clears only its own extraction rows (idempotent retry).
No new queue was introduced (durable Celery/Redis still the documented
production move before Steps 5–9 workloads).

## Safety limits (configurable, `backend/app/core/config.py`)
`max_pages=300`, file-size limit inherited from upload (`MAX_UPLOAD_MB`),
`processing_timeout_seconds=300`, OCR settings. Encrypted PDFs →
`pdf_encrypted`; corrupt → `pdf_corrupt`; oversized page count →
`pdf_too_many_pages`. Protection is never bypassed. Logs never contain
document text (stage counts/messages only).

## Database (migration `f4de27186301`)
New: `extracted_pages`, `extracted_sections`, `extracted_clauses`,
`extracted_fields`, `extracted_tables`, `processing_logs`;
`analyses.extraction_status` added (server_default `not_started` — verified
safe on a populated DB copy: Step 3 rows preserved). See
`database-schema.md` (updated in Step 3; new tables follow the same patterns:
UUID PKs, FKs to documents/analyses, indexes on document/analysis/page).
