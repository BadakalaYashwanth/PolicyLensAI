# Step 14 — Multilingual PDF generation

## Decision

- **English reports: unchanged ReportLab renderer** (Step 10).
- **Non-English reports: WeasyPrint HTML renderer** over the same
  `ReportData` (`app/services/reporting/pdf_html.py`).

## Why not ReportLab for Indic scripts

ReportLab draws text glyph-by-glyph without proper complex-text shaping:
vowel signs, conjuncts, and reordering come out broken for Telugu, Tamil,
Malayalam, Bengali, Kannada, Gujarati, Gurmukhi, and Devanagari. This was
verified experimentally — glyphs appeared but words were mis-shaped
(`screenshots/fonttest-*`). PyMuPDF drawing had the same problem. WeasyPrint
uses HarfBuzz shaping and rendered all scripts, including ₹ and %, correctly.

## Fonts (bundled, no runtime downloads)

16 static Noto TTFs (~2.1 MB) under `backend/app/services/reporting/fonts/`:
Regular + Bold for Devanagari, Telugu, Tamil, Kannada, Malayalam, Bengali,
Gujarati, and Gurmukhi. Hindi and Marathi share Devanagari. The renderer
declares them via `@font-face` from the local directory only.

## How a localized report is produced

1. `create_report(..., language)` validates and persists `language` plus
   generation `translation_status` / `original_language` on the report row.
2. Generation builds the usual `ReportData`, then `localize_report_data`
   swaps in translated titles/explanations/questions while preserving
   originals and evidence excerpts verbatim, and computes the worst-case
   translation status across findings.
3. `pdf_html.py` renders localized sections, meta lines, footer, and
   disclaimers from `STRINGS`; fallback findings carry an honest localized
   note that the source text is shown.
4. The PDF is stored exactly like English reports (versioned, owner-only
   download). Report rows expose `language`, `translation_status`, and
   `original_language` in the API.

## Verification

- Smoke: all 9 Indic languages rendered 4–5 page PDFs (31–46 KB on smoke
  data) with `deterministic_template` status, `20%` / `Clause 4.2` /
  original excerpt preserved.
- Live: Telugu full report generated through the real API — 67,603 bytes,
  12 pages, status (in report row) `deterministic_template`, original
  language `en`. Sample saved at `samples/step14-live-telugu-report.pdf`;
  page-1 screenshot at `screenshots/step14-report-te-p1.png`.
- Regression: English PDF path untouched; Step 10 tests still pass within
  the 139-test suite.

## Limitations

- Localized PDFs inherit the partial-coverage limits of the translation
  layer (overview values and why/risk text remain source English).
- Rendering time for WeasyPrint reports is a few seconds (live Telugu
  report ≈ 3.9 s generation) — acceptable for the async job model.
