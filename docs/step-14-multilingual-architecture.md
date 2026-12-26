# Step 14 — Multilingual architecture

## Goal

Let a user read their PolicyLens analysis, assistant answers, PDF reports, and
email/WhatsApp previews in their preferred language — without ever presenting a
translation that is worse than the English original, and without ever altering
evidence excerpts, numbers, or clause references.

## Design principles

1. **English stays the source of truth.** Analyses are always generated in
   English from the document. Localization is a presentation-layer transform
   applied when data is read, never a re-analysis. Originals are always
   preserved alongside translations (`FindingOut.explanation` +
   `translated_explanation`) so the UI can toggle back to the source text.
2. **Deterministic first, machine translation second, honest fallback last.**
   App-generated statement shapes (the exact sentences the rule engine and
   assistant composer emit) are translated by per-language templates. Free
   text goes to a guarded LLM path only when an LLM is configured; otherwise
   the English original is returned with status `fallback_english`. Nothing
   is ever silently half-translated.
3. **Numbers and references are untouchable.** Every candidate translation is
   validated (`validate_translation`): all amounts, percentages, durations,
   and clause/page references in the source must survive verbatim. A changed
   number (20% → 21%) rejects the candidate outright.
4. **Evidence excerpts are never translated.** Policy quotes remain in the
   document's original language in the UI, the assistant, and PDFs. Only the
   surrounding reference line ("Evidence (page 1): …") is localized.
5. **Status is always visible.** Translated content carries a status —
   `deterministic_template`, `machine_translation`, or `fallback_english` —
   and the UI badges non-English content as machine translation.

## Components

### Translation service (`backend/app/services/translation_service.py`)

- Language registry `LANG_ORDER = (en, te, hi, ta, kn, ml, bn, mr, gu, pa)`
  with script metadata for detection and font selection.
- `STRINGS` — 23 UI/report/delivery strings × 10 languages (chrome, headings,
  disclaimers, email/WhatsApp framing). The frontend dictionary
  (`frontend/src/lib/i18n.ts`) is **generated** from this table so backend and
  frontend can never drift.
- `GLOSSARY` — 33 insurance terms × 10 languages (see
  `docs/step-14-insurance-terminology-glossary.md`).
- `QUESTION_PHRASES` — localized "questions to ask your insurer" phrasing,
  plus `question_to_english_terms` which maps a localized user question back
  to English retrieval terms so grounding still runs against the English
  document index.
- Deterministic statement templates for the app's own generated sentences
  (co-payment, waiting periods, deductibles, exclusions, room-rent limits,
  claim conditions, coverage statements…), applied sentence-by-sentence so
  multi-sentence assistant answers translate fully when every sentence
  matches a template.
- Script-based language detection for the 9 Indic languages (Unicode block
  occupancy) used when a conversation/user has no saved language.
- Guards: statements containing a missing upstream value (`of None`) are
  refused rather than translated; multi-sentence texts are never swallowed
  into a single-sentence template capture.
- `localize_*` helpers used by analysis, reporting, assistant, email, and
  WhatsApp services; `localized_delivery` builds localized email/WhatsApp
  framing text.

### Language persistence (migration `c9d0e1f2a3b4`)

| Column | Purpose |
|---|---|
| `users.preferred_language` | Saved per-user preference |
| `reports.language`, `reports.translation_status`, `reports.original_language` | What a generated report contains and how it was produced |
| `assistant_conversations.language`, `assistant_messages.language` | Per-conversation language |
| `email_deliveries.language`, `whatsapp_deliveries.language` | Language of delivered content |

All default to `en`/`source`; existing rows are preserved.

### Language resolution order

- **Analysis view:** explicit `?language=` → user's saved preference → `en`.
- **Assistant:** explicit → saved conversation language → script detection
  on the user's message → `en`.
- **Report generation:** explicit request language (validated) → `en`.
- **Email/WhatsApp:** explicit → report's language → `en`.
- **Frontend:** selector → `localStorage` (`policylens-language`) →
  backend preference (`PATCH /auth/me/language`).

### Frontend

`AppLayout` provides a `LanguageContext` (`useLanguage()`); the header and
sidebar selectors write through to localStorage and, when signed in, to the
backend preference. `FindingCard` shows the localized title/explanation by
default with a "View original / View translation" toggle, a "Machine
translation" badge, and a fallback note when the explanation could not be
translated. Chat, report generation, and delivery previews pass the selected
language to the API.

### PDFs

English reports keep the existing ReportLab renderer. Non-English reports are
rendered by a WeasyPrint HTML renderer over the same `ReportData`, using
bundled Noto fonts — see `docs/step-14-multilingual-pdf-generation.md`.

## Known limitations

- The Policy Overview card (extracted field labels/values) is only lightly
  localized: values are source-document text and stay verbatim.
- Finding "why it matters" / risk explanations and status badges
  ("Explicitly stated in policy", "Benefit · Page 1") remain English in the
  UI; the finding title and explanation are localized.
- Report section chrome in the web UI ("Report", "Generate full report",
  "Your reports") remains English; the generated PDF content is localized.
- Deterministic templates cover the app's generated statement shapes. Free
  text uses the guarded LLM path only if an LLM is configured; in this
  environment none is, so free text honestly falls back to English with
  status `fallback_english`.
- No native-speaker review has been performed; no translation-accuracy
  percentage is claimed (see `docs/step-14-translation-evaluation.md`).
