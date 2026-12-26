# PDF Processing Test Results — PolicyLens AI (Step 4)

Date: 2026-12-25 · Fictional synthetic dataset generated in-test with PyMuPDF
(`backend/tests/test_pdf_pipeline.py`). No real customer documents used.

## Dataset (8 scenarios)
1. **Text policy** (4 pp.): schedule labels, waiting periods, co-payment,
   deductible, room rent, definitions, exclusions (incl. negation clause),
   claim procedures, conditions + a drawn grid table.
2. **Scanned policy**: text page rasterized to an image-only PDF.
3. **Corrupt PDF**: `%PDF-` header + garbage.
4. **Encrypted PDF**: AES-256, user password set.
5. **Sparse document**: one sentence, no policy details (missing-info case).
6. Cleaner unit cases (negation/amounts/numbering/hyphen-break).
7. OCR unit case (mocked `image_to_data`).
8. Ownership + reprocess scenarios.

## Results — backend pytest: 29 passed (21 Step 3 + 8 Step 4)
New Step 4 coverage: page-by-page extraction (4 pages, page refs), negation
clause intact as exactly one clause on page 3, section categories
(policy_schedule/waiting_periods/exclusions/claim_procedures…), table detected
with `Benefit` header, granular processing-stage logs, scanned-page
`needs_ocr` → document `review_required` (sandbox has no Tesseract binary —
see `ocr-implementation.md`), corrupt → failed `pdf_corrupt`, encrypted →
failed `pdf_encrypted` (protection not bypassed), missing fields explicit
`not_found`, extraction-endpoint ownership 404s, reprocess creates a new
attempt and completes.

## Measured extraction quality (text policy, manually verified ground truth)
Ground truth: 11 scalar fields with expected substring + page.
- **Exact-substring accuracy: 11/11 = 1.00**
- **Precision: 1.00 · Recall: 1.00** (scalar rows deduplicated per field)
- **Page-reference accuracy: 11/11 = 1.00**
- Clauses segmented: 22 · Tables detected: 1/1
- Failure rate on dataset: 0 unexpected crashes (corrupt/encrypted fail safely by design)

⚠️ These numbers describe this small, cleanly-typeset **synthetic** set only.
They must not be read as accuracy on real-world policies (varied layouts,
scans, fonts). OCR quality could not be measured end-to-end in this sandbox
(no Tesseract binary); the OCR path is unit-verified with a mock and will
produce real measurements once Tesseract is present (Docker image includes it).

## Defects found & fixed during Step 4 testing
1. Schedule `Label: value` lines swallowed as Title-Case headings → page-1
   clauses lost. Fixed (label lines excluded from heading detection; each
   label line segmented as its own clause).
2. Bare "Insurer" label captured a stray "." from a sentence → generic label
   removed, degenerate captures rejected.
3. Waiting-period transform crashed (unit outside regex capture) and wedged
   the job on SQLite lock contention → fixed capture; pipeline converts
   unexpected errors to safe failures; failure-marking now runs in a fresh
   session after rollback; stage logs commit mid-pipeline for observability.
4. `next build` while the dev server ran corrupted its `.next` cache →
   cleared cache and restarted the dev server (build and dev must not run
   concurrently in one directory).

## Frontend E2E (`screenshots/run_step4_checks.py`): 16/16 passed
Real upload → real processing → overview populated from extraction →
extraction review page (fields incl. explicit Not-found, page tabs,
section list, clause filter with intact negation clause, rendered table,
stage logs) → cross-user 404. Screenshots 18–22 in `screenshots/`.
Frontend `tsc`/`lint`/`build` ✅.
