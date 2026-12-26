# Frontend Architecture — PolicyLens AI (Step 2)

## Context
Step 1 audit found **no existing frontend** (empty workspace). Step 2 therefore
scaffolded the frontend in place at `frontend/` per the Step 1 baseline stack:
Next.js 14 (App Router) + React 18 + TypeScript + Lucide icons. No backend exists
yet; all data flows through the labelled mock service in `src/lib/api.ts`
(see `api-integration.md`).

## Directory structure
```
frontend/
├── package.json / tsconfig.json / next.config.mjs / .eslintrc.json
├── .env.example            # API base URL + max upload size (must match backend)
└── src/
    ├── app/
    │   ├── layout.tsx              # Root layout → AppLayout
    │   ├── globals.css             # Design tokens + responsive/a11y styles
    │   ├── page.tsx                # /  Dashboard
    │   ├── analysis/[id]/page.tsx  # /analysis/[id]  Results
    │   ├── policies/page.tsx       # /policies
    │   └── history/page.tsx        # /history
    ├── components/
    │   ├── layout/   AppLayout, Sidebar, Header
    │   ├── upload/   PdfUpload, FilePreview, UploadStatus
    │   ├── analysis/ PolicyOverview, ProsSection, ConsSection,
    │   │             QuestionsSection, FindingCard, EvidenceViewer
    │   ├── assistant/ ChatPanel, ChatMessage, SuggestedQuestions
    │   ├── reports/  ReportActions, EmailPreview, WhatsAppPreview, Modal
    │   └── ui/       States (Loading/Error/Empty/SampleDataNotice)
    └── lib/
        ├── types.ts    # Shared contracts (mirror Step 1 Finding schema)
        ├── config.ts   # Env-based config (API URL, max upload MB)
        ├── api.ts      # PolicyLensApi interface + Mock/Http implementations
        └── mock-data.ts# Fictional sample document/analysis (labelled)
```

## Routes
| Route | Purpose |
|---|---|
| `/` | Dashboard: upload card + processing + recent analyses |
| `/analysis/[id]` | Results: overview, pros, cons, questions, evidence, assistant, report actions |
| `/policies` | My Policies: document management (search/filter/sort/delete) |
| `/history` | Analysis History: analysis-run records + report availability |

**Policies vs History decision:** both exist and are deliberately different —
Policies manages *uploaded documents*; History lists *analysis runs* and whether a
report exists. If the Step 3 backend makes them converge, merge then (documented here).

## Layout & design system
- Persistent sidebar (brand, New Analysis, Dashboard/My Policies/Analysis History,
  language selector, Settings/Help placeholders, guest profile) + compact header
  (page context, language selector, account avatar). Sidebar becomes a drawer with
  backdrop under 860px; hamburger button in header.
- Tokens exactly as specified: bg `#F7F9FC`, card `#FFFFFF`, text `#172B43`,
  secondary `#68778A`, accent `#2476C7`, success `#16834A`, warning `#D58B20`,
  danger `#C74747`, border `#E5EAF0`; rounded cards, subtle borders, Lucide icons.
- No gradients, no charts, no AI jargon in UI copy; status never conveyed by colour
  alone (icon + text label + badge text).

## State management
Local React state + service-layer calls; processing status is polled from
`api.getProcessingStatus` (mock increments stages; HTTP will poll the real backend).
No global store added (unnecessary at this step).

## Accessibility
Semantic landmarks/headings, labelled controls, `aria-expanded` evidence toggles,
`role=dialog`/`aria-modal` modals with Escape-to-close and initial focus, visible
`:focus-visible` outlines, 44px touch targets, error text with `role=alert`.
