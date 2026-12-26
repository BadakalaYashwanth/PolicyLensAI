# API Integration — PolicyLens AI Frontend (Step 2)

## Principle
The frontend talks to the backend **only** through the service layer in
`frontend/src/lib/api.ts`. No endpoints exist yet (backend = Step 3), so the
default implementation is a **mock** that is kept fully separate from the HTTP
implementation and labelled in the UI wherever its data appears.

## Selection logic
```ts
export const api: PolicyLensApi = config.apiBaseUrl
  ? new HttpApiService(config.apiBaseUrl)   // NEXT_PUBLIC_API_BASE_URL set
  : new MockApiService();                   // default until Step 3
```
`usingMockApi` drives the "Sample data / Development mode" banners.

## Service interface (`PolicyLensApi`)
| Method | Mock behaviour (Step 2) | HTTP path (Step 3 target) |
|---|---|---|
| `uploadDocument(file)` | delays, returns sample id | `POST /documents/upload` (multipart) |
| `getProcessingStatus(id)` | advances 5 labelled stages, then `completed` | `GET /documents/{id}/status` |
| `getAnalysis(id)` | fictional sample analysis (`lib/mock-data.ts`) | `GET /documents/{id}/analysis` |
| `listRecentAnalyses()` | one fictional record | `GET /documents?recent=true` |
| `listPolicies()` | one fictional record | `GET /documents` |
| `listHistory()` | one fictional record | `GET /documents/history` |
| `deleteDocument(id)` | mock no-op (row removed client-side with notice) | `DELETE /documents/{id}` |
| `askQuestion(id, q)` | keyword-based canned replies with source pages | `POST /documents/{id}/ask` |
| `getReportDownloadUrl(id)` | throws "not connected (Step 10)" | `GET /documents/{id}/report` |

## Missing backend dependencies (Step 3+)
1. REST API + auth + PostgreSQL models (Step 3) — unblocks all HTTP methods above.
2. PDF processing pipeline (Step 4) — real processing statuses replace mock stages.
3. Analysis/findings producers (Steps 5–9) — real overview/pros/cons/questions/chat.
4. Report service (Step 10) — enables Download PDF (currently disabled by design).
5. MCP email (Step 12) / WhatsApp (Step 13) — enables actual sending behind the
   existing preview modals; no UI changes needed beyond wiring confirm handlers.
6. Multilingual generation (Step 14) — language selectors are UI-ready placeholders.

## File-validation contract
Frontend checks (extension `.pdf`, MIME `application/pdf`, size ≤
`NEXT_PUBLIC_MAX_UPLOAD_MB`) are UX-only. The backend **must** enforce the same
limit (keep the env values identical) and re-validate independently.

## Step 3 update — real backend wired (2026-12-25)
The HTTP implementation now targets the real FastAPI API (`/api/v1`):
register/login with JWT stored in localStorage (`/login` page), upload →
analyse → 1.5s status polling, document/history lists, and analysis results
with `pipeline_pending` honest-empty states. `NEXT_PUBLIC_API_BASE_URL=/api/v1`
uses the Next.js dev-server rewrite proxy to `BACKEND_INTERNAL_URL`
(default `http://localhost:8000`). Ask (501) and report download (501/404)
surface the server's safe messages as UI errors. Mock remains available and
fully separate when the env var is unset. Contracts: `docs/api-contracts.md`.
