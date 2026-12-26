# Step 14 — Translation evaluation

## What was evaluated

Step 14 must not claim translation quality it has not measured. This report
records **structural correctness** (coverage, numeric safety, fallback
honesty, rendering) — it does **not** claim linguistic accuracy, fluency, or
native-speaker approval. No native-speaker review has been performed and no
accuracy percentage is quoted anywhere in the product or docs.

## Method

1. **Completeness checks** — `STRINGS` (23 keys) and `GLOSSARY` (33 terms)
   must be non-empty for all 10 languages; enforced by unit tests.
2. **Deterministic-template smoke** — canonical app-generated statements
   (co-payment, waiting period, PED waiting period, deductible, exclusion,
   room rent, claim condition, coverage) translated for all 9 non-English
   languages; status must be `deterministic_template` and numbers/clause
   references must survive verbatim.
3. **Numeric guard** — `validate_translation` accepts preserved numbers
   (`20%`, `Rs. 25,000`, `Clause 4.2`) and rejects altered ones (20 → 21).
4. **Honest fallback** — free text with no template match and no LLM
   configured must return the English original with `fallback_english`,
   never a fabricated translation. Statements containing a missing upstream
   value (`of None`) are refused for the same reason.
5. **Multi-sentence safety** — assistant answers are translated
   sentence-by-sentence; a single-sentence template must never swallow the
   following sentence into a captured value.
6. **Script detection** — sample texts in each Indic script detect to the
   correct language; English/empty detect to `en`.
7. **PDF rendering smoke** — all 9 Indic languages rendered to PDF; page
   counts and preserved tokens (`20%`, `Clause 4.2`, original excerpt)
   checked; page 1 visually inspected (Telugu).
8. **Live end-to-end** — real API + browser flows in Telugu: preference
   patch → localized analysis → assistant answer (Telugu, English evidence)
   → generated Telugu PDF report (67,603 bytes) → UI-generated report
   reaching Ready. Screenshots 54–58 in `screenshots/`.

## Results (structural)

| Check | Result |
|---|---|
| STRINGS/GLOSSARY completeness ×10 | ✅ enforced by tests |
| Deterministic templates, 9 languages | ✅ canonical statements translate, numbers preserved |
| Numeric guard (accept preserved / reject altered) | ✅ |
| Free-text fallback honesty (no LLM configured) | ✅ `fallback_english`, original preserved |
| `of None` malformed-statement guard | ✅ refused → fallback |
| Multi-sentence assistant answers | ✅ per-sentence templates (e.g. waiting-period answer in te/hi/ta) |
| Script detection, 9 Indic + en | ✅ sampled correctly |
| PDF smoke, 9 Indic languages | ✅ 4–5 pages each on smoke data; live Telugu report 12 pages, 67,603 B |
| Live browser E2E (Telugu) | ✅ 7/7 checks + assistant-answered + report-Ready |
| Backend suite | ✅ 139 passed (128 prior + 11 Step 14) |

## Known quality gaps (not measured, not hidden)

- Template phrasing has not been reviewed by native speakers; register,
  honorifics, and regional variants are unverified.
- Finding "why it matters"/risk text, Policy Overview values, and status
  badges remain English (documented partial coverage).
- The guarded LLM free-text path is untested live (no LLM credentials in
  this environment); when unconfigured it correctly reports
  `fallback_english`.
- Upstream data caveat: the rule engine can emit a malformed finding
  (`co-payment of None`). Translation refuses it rather than inventing a
  value; fixing value extraction is upstream work, not translation work.

## How to raise quality later

Add native-speaker review of `STRINGS`/`GLOSSARY`/templates per language;
golden-sample translations for canonical statements; then, only with those
measurements in hand, quote quality metrics.
