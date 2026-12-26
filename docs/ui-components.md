# UI Component Documentation — PolicyLens AI (Step 2)

All components live under `frontend/src/components/`. Props are typed in
`src/lib/types.ts`.

## Layout
| Component | File | Purpose |
|---|---|---|
| `AppLayout` | `layout/AppLayout.tsx` | Persistent shell; owns sidebar-open + language state |
| `Sidebar` | `layout/Sidebar.tsx` | Brand, New Analysis, nav (Dashboard/My Policies/Analysis History), language select, Settings/Help (placeholders), guest profile; mobile drawer + backdrop |
| `Header` | `layout/Header.tsx` | Compact header: menu button (mobile), title/subtitle, language selector, avatar |

## Upload
| Component | Purpose |
|---|---|
| `PdfUpload` | Drag-and-drop + browse; validates extension/MIME/size (from `config.maxUploadMb`, env-driven — never a divergent hardcoded limit); file preview; remove; "Upload and Analyse" |
| `FilePreview` | Selected file name + human-readable size + remove action |
| `UploadStatus` | 5-stage stepper (Uploading → Reading → Extracting → Analysing → Preparing); no fake percentages; completed → "View Analysis Results"; failed → retry; mock stages clearly labelled |

## Analysis
| Component | Purpose |
|---|---|
| `PolicyOverview` | Provider/name/type/sum insured/premium/period/waiting/co-pay/conditions; missing values show "Not found in the uploaded document." |
| `ProsSection` / `ConsSection` | "What is good about this policy?" / "What should you be careful about?" — green/amber accent **plus** icon + text badges (never colour-only) |
| `FindingCard` | Title, explanation, why-it-matters/impact, evidence-status badge, page badge, expandable evidence |
| `EvidenceViewer` | Expandable: original clause quote, page number, document name, clause reference, evidence status |
| `QuestionsSection` | Question + reason + related condition + page; per-question Copy and Copy All Questions (clipboard with fallback message) |

## Assistant
| Component | Purpose |
|---|---|
| `ChatPanel` | Conversation for current analysis: bubbles, loading "Thinking…", error state, clear conversation, mock-mode notice |
| `ChatMessage` | User/assistant bubble; assistant shows "Source: Page N" |
| `SuggestedQuestions` | Chips: cover, exclusions, waiting periods, why disadvantaged, simple language |

## Reports
| Component | Purpose |
|---|---|
| `ReportActions` | Download PDF (disabled + explanation until Step 10), Send via Email, Send via WhatsApp |
| `EmailPreview` | Modal: recipient/subject/optional message + live preview; validates email; **Confirm Send never sends in Step 2** — shows an explicit "nothing was sent" notice (real sending = Step 12 MCP) |
| `WhatsAppPreview` | Modal: E.164 phone validation, optional message, delivery method (secure expiring link default); same no-send rule (Step 13 MCP) |
| `Modal` | Accessible dialog: `aria-modal`, Escape close, backdrop click, focus to close button |

## Shared UI (`ui/States.tsx`)
`LoadingState`, `ErrorState` (with retry), `EmptyState`, `SampleDataNotice`
(fictional-data banner used wherever mock content appears).
