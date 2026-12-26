# UI Redesign Plan — PolicyLens AI

> Simple, wireframe-driven interface. **The actual wireframe asset was not provided in Step 1** — this plan follows the textual wireframe description in the brief and should be reconciled with the real asset once supplied. No implementation in Step 1.

## 1. Design principles
- Ordinary users never see ML/agent/vector internals.
- Evidence is one tap away (page ref + excerpt) on every Pros/Cons/Question.
- Delivery actions always show a **preview + explicit confirmation**.
- Responsive (mobile-first), accessible (WCAG AA), keyboard-navigable.

## 2. Layout: narrow sidebar + content
- **Sidebar** (narrow, persistent): PolicyAI logo, `New Analysis`, `Document history`.
- **Content** area changes by screen (below).

## 3. Screens & components

### Screen A — Initial / Landing
- `UploadDropzone`: drag-drop + browse; validates PDF; shows name/size.
- On select → triggers upload + transitions to Screen B.

### Screen B — Processing
- `ProcessingStatus` stepper: Validation → Extraction → Analysis → Report.
- States: idle / active (progress) / success / error (with retry).

### Screen C — Results
- `PolicyOverview` card.
- `ProsList` — cards; each has `EvidenceChip` (page + excerpt popover).
- `ConsList` — cards; each explains *why it matters* + `EvidenceChip`.
- `QuestionsList` — items with reason + source.
- `AssistantEntry` ("Ask About This Policy") → opens chat.

### Screen D — Assistant
- `AssistantChat`: message list + input; contextual to current `document_id`.
- Shows cited excerpts inline; rejects unsupported answers gracefully.

### Screen E — Delivery
- `ReportDownloadButton` (detailed PDF; short option).
- `EmailPreviewModal`: subject + message + recipient + attachment note → **Confirm**.
- `WhatsAppPreviewModal`: number + message preview → **Confirm**.
- Both modals block send until explicit confirm; show ownership/consent notes.

## 4. Shared components
- `EvidenceChip`, `LoadingState`, `ErrorState`, `ConfirmDialog`, `LanguageSelector`, `MarkdownRenderer`.

## 5. API integration
- Typed client in `frontend/lib/api.ts` mirroring FastAPI schemas (reuse the Finding schema contract).
- React Query / SWR for status polling + caching.

## 6. States to handle
- Upload validation failure, processing failure (retry), no findings (`Not found` messaging), partial analysis (`Requires review` badges), network errors, delivery failures (retry).

## 7. Open questions (need your input)
- Provide the actual wireframe image for pixel-accurate layout.
- Confirm brand colors / logo assets.
- Confirm default language + language selector placement.
