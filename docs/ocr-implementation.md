# OCR Implementation — PolicyLens AI (Step 4)

## Engine: Tesseract via pytesseract
Chosen for: local/free operation, mature English accuracy, tiny install
(raw Tesseract + `eng` data), and Indic packs (`tel`, `hin`, `tam`, …) can be
added for Step 14 by configuration alone. PaddleOCR was rejected for Step 4:
heavier dependencies and GPU-oriented footprint disproportionate to English
insurance PDFs today; the service boundary (`ocr_service.ocr_page`) is where
an engine swap would happen later. EasyOCR/other cloud OCR: not used (local
processing requirement, no external calls with private documents).

## Detection rule (`page_processor.py`)
A page is scanned-candidate when native text < `OCR_MIN_TEXT_CHARS` (default
20) **and** (page contains images or is effectively empty). OCR runs only then.
Pages with usable native text never touch OCR.

## Execution
`ocr_service.ocr_page(page)`: renders the page at `OCR_DPI` (200) via
PyMuPDF → PIL image → `pytesseract.image_to_data(lang=OCR_LANGUAGE)`.
Stored per page: `extraction_method=ocr_tesseract`, `ocr_engine`,
`ocr_language`, mean word `ocr_confidence` (metadata only — **never treated
as factual correctness**), `extraction_status=ocr_applied`.
Empty OCR output → `ocr_failed` with a safe message. Native text is never
silently replaced: method/status always record what produced the text,
and both original/native and OCR-derived text paths are traceable per page.

## Environment reality in this sandbox ⚠️
The **Tesseract binary is not installed here and cannot be installed**
(non-root sandbox; `apt-get` lock denied, `sudo` requires a password).
Behaviour is therefore:
- Scanned pages are detected and marked `needs_ocr` with an explanatory
  safe message; document lands in `review_required` (not silently skipped,
  not faked). Verified by test with a rasterized (image-only) PDF.
- The OCR integration path is unit-tested with a mocked
  `pytesseract.image_to_data` (text + confidence recording verified).
- The production `backend/Dockerfile` installs `tesseract-ocr` via apt, so
  the Docker deployment runs real OCR. **Action for the user/host:** ensure
  `tesseract-ocr` (+ `tesseract-ocr-eng`) is present wherever the backend
  runs without Docker; then scanned PDFs OCR automatically with no code change.

## Retry
Failed/needs-OCR pages are re-attempted on document reprocess (new analysis
attempt) once the engine is available.
