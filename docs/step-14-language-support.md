# Step 14 — Language support matrix

## Supported languages (10)

| Code | Language | Script | UI chrome | Findings | Assistant | PDF report | Email/WhatsApp preview |
|------|----------|--------|-----------|----------|-----------|------------|------------------------|
| en | English | Latin | ✅ source | ✅ source | ✅ source | ✅ ReportLab | ✅ source |
| te | Telugu | Telugu | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| hi | Hindi | Devanagari | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| ta | Tamil | Tamil | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| kn | Kannada | Kannada | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| ml | Malayalam | Malayalam | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| bn | Bengali | Bengali | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| mr | Marathi | Devanagari | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| gu | Gujarati | Gujarati | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |
| pa | Punjabi | Gurmukhi | ✅ | ✅ template | ✅ template | ✅ WeasyPrint | ✅ |

"Template" = deterministic per-language templates for app-generated
statements; unmatched free text falls back to English with an explicit
`fallback_english` status (or the guarded LLM path when configured).

## What is localized, surface by surface

- **App chrome** (sidebar nav, header subtitle, buttons, notes): full
  `STRINGS` coverage, 23 keys × 10 languages, generated into the frontend.
- **Analysis page**: title, MT disclaimer/fallback notice, Pros/Cons/
  Questions headings, finding titles + explanations, evidence reference
  lines. Evidence excerpts, numbers, and clause references stay verbatim.
- **Policy assistant**: answers localized when the composed English answer
  matches templates (sentence-by-sentence); retrieval maps localized
  questions to English terms; evidence excerpts stay in the document's
  language. Suggestions/follow-ups localize via `STRINGS` frames.
- **PDF reports**: full localized rendering for non-English (headings,
  sections, meta, footer, disclaimers, fallback notes) via WeasyPrint;
  original excerpts verbatim. English unchanged (ReportLab).
- **Email / WhatsApp**: localized subject/caption/preview framing via
  `localized_delivery`; the attached PDF carries the report's language;
  WhatsApp template-mode honesty note appended when applicable.

## Detection

Users with no saved preference get script-based detection (Unicode block
occupancy) for assistant conversations: Telugu text → `te`, Devanagari →
`hi`/`mr` (first match), etc. Empty/ambiguous input → `en`.

## Partial coverage (honest list)

- Policy Overview card: labels and extracted values remain English/source.
- Finding "why it matters" and risk text: English.
- Status/priority badges in finding cards: English.
- Report-actions UI section labels: English (the PDF itself is localized).
- Free-text explanations that match no template and have no LLM configured:
  English original returned with `fallback_english` badge/note.

## Validation

Unknown language codes are rejected (`validate_language`) at every entry
point (preference patch, analysis query, report generation, assistant,
delivery previews). Per-user isolation is unchanged: language fields ride on
owner-scoped records and cross-user access still returns 404.
