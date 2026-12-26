# Product Workflow — PolicyLens AI

> Maps the 9 product features to the user journey and the screens/components that must be built. No implementation exists yet.

## 1. Product features (from brief)
1. Simple policy explanations.
2. Pros of the policy.
3. Cons & limitations.
4. Important questions to ask the provider.
5. Evidence-backed findings with original page references.
6. Follow-up Q&A via AI assistant.
7. Downloadable PDF analysis report.
8. Report delivery via Email (MCP).
9. Report delivery via WhatsApp (MCP).

## 2. User journey (wireframe-driven)

### Screen 0 — Initial (landing)
- **Narrow left sidebar**: PolicyAI branding, "New Analysis", "Document history".
- **Large central PDF upload area**: drag-drop or browse; accepts PDF; shows file name + size + validation.
- **No technical internals** shown to ordinary users.

### Screen 1 — After upload (processing)
- Processing status stepper: Validation → Extraction → Analysis → Report.
- Indeterminate + percentage states; error state with retry.

### Screen 2 — Results
- **Policy overview** (insurer, product, sum insured, tenure, premium if found).
- **Pros** (cards with evidence chip → page ref).
- **Cons / Limitations** (cards with evidence, explanation of why it matters).
- **Questions to Ask** (list with reason + source).
- **Ask About This Policy** (assistant entry point; contextual chat).

### Screen 3 — After analysis (delivery)
- **Download PDF** (detailed report).
- **Send via Email** → preview modal → explicit confirm.
- **Send via WhatsApp** → number + preview → explicit confirm.

## 3. State machine (document)
```
uploaded → validating → extracting → analyzing
        → analyzed → report_ready → (delivered_email | delivered_whatsapp | downloaded)
        → failed (with reason, retry allowed)
```

## 4. Screen → component → capability mapping

| Screen | Component(s) | Backend endpoint (proposed) |
|--------|-------------|------------------------------|
| Landing | `Sidebar`, `UploadDropzone` | `POST /api/v1/documents` |
| Processing | `ProcessingStatus` | `GET /api/v1/documents/{id}/status` |
| Results | `PolicyOverview`, `ProsList`, `ConsList`, `QuestionsList` | `GET /api/v1/analysis/{doc_id}` |
| Assistant | `AssistantChat` | `POST /api/v1/assistant/ask` |
| Delivery | `ReportDownload`, `EmailPreviewModal`, `WhatsAppPreviewModal` | `GET /api/v1/reports/{id}`, MCP tools |

## 5. Acceptance criteria (Step 2/7/10)
- A user can upload a PDF and, without seeing ML/agent internals, reach Pros/Cons/Questions.
- Every Pros/Cons/Question shows a page reference + excerpt on demand.
- Email/WhatsApp send only after preview + explicit confirmation.
- Report can be downloaded as PDF in selected language.

## 6. Out of scope for ordinary users
- Model confidence, agent graph, MCP internals, vector search metrics.
- These may appear only in an admin/debug view (future).
