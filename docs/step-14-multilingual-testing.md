# Step 14 — Multilingual testing report

## Automated tests

`backend/tests/test_step14.py` — **11 tests**, all passing:

1. `test_language_validation` — unknown codes rejected; all 10 codes valid.
2. `test_strings_and_glossary_complete` — 23 UI strings × 10 languages and
   33 glossary terms × 10 languages, no empty entries.
3. `test_script_detection_all_languages` — sampled text per Indic script
   detects correctly; English/empty → `en`.
4. `test_numeric_guard` — preserved numbers (`20%`, `Rs. 25,000`, clause
   refs) accepted; altered numbers rejected.
5. `test_deterministic_translation_all_languages` — canonical statements
   (co-payment etc.) translate for every non-English language with
   `deterministic_template` status and intact numbers.
6. `test_free_text_falls_back_honestly` — unmatched free text returns the
   English original with `fallback_english` (no LLM configured).
7. `test_question_localization_and_term_mapping` — localized questions
   render and map back to English retrieval terms.
8. `test_pdf_render_all_indic_languages` — WeasyPrint PDFs render for all
   9 Indic languages; numbers/clause/excerpt preserved.
9. `test_language_preference_persistence` — `PATCH /auth/me/language`
   saves and returns the preference; invalid code rejected.
10. `test_analysis_report_and_delivery_localization` — full API flow:
    localized analysis (real 20% co-payment finding), Telugu PDF report
    (`language`/`translation_status`/`original_language` on the row),
    localized email/WhatsApp previews with stored `language`.
11. `test_cross_user_isolation_and_telugu_assistant` — another user cannot
    read the localized analysis/report; Telugu assistant answer is
    localized while evidence excerpts remain original English.

## Regression

- Full backend suite: **139 passed** (128 pre-Step-14 + 11 Step 14), run
  with dev servers stopped to avoid sandbox resource starvation.
- Frontend: `tsc --noEmit` clean; `next build` succeeds for all routes.

## Live verification (against running servers)

API flow (httpx): register → patch preference to `te` → upload rich policy →
analyse → `GET analysis?language=te` (deterministic translations; the
malformed `of None` finding correctly `fallback_english` with English
preserved) → Telugu assistant Q&A (fully Telugu answer via per-sentence
templates; evidence verbatim English) → Telugu report ready
(`deterministic_template`, 67,603 B, saved to
`samples/step14-live-telugu-report.pdf`).

Browser flow (Playwright, screenshots 54–58):

| # | Check | Result |
|---|-------|--------|
| 1 | Login lands on dashboard | ✅ |
| 2 | Telugu analysis heading + MT disclaimer | ✅ |
| 3 | Telugu co-payment finding visible | ✅ |
| 4 | Original/translation toggle present; shows English | ✅ |
| 5 | Assistant panel visible; answers in Telugu | ✅ |
| 6 | UI "Generate full report" reaches Ready | ✅ |

## Not tested / not claimed

- LLM free-text translation (no credentials in this environment) — the
  fallback path is tested instead.
- Native-speaker quality review — not performed; no accuracy claim made.
- Email/WhatsApp actual sends in non-English (providers unconfigured since
  Steps 12–13) — previews and stored language are tested.
