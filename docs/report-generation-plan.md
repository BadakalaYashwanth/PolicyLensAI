# Report Generation Plan — PolicyLens AI

> PDF report service design. **Not implemented in Step 1.** Prefer **ReportLab** (no suitable existing service). Reports carry evidence, page refs, and a disclaimer.

## 1. Report service responsibilities
- Compose a structured PDF from validated findings + policy overview.
- Support detailed vs short variants and language selection.
- Store securely, version reports, and serve downloads (owner-scoped).
- Never embed secrets or expose documents via public URLs.

## 2. Report sections (detailed)
1. **Policy overview** — insurer, product, sum insured, premium, tenure, inception.
2. **Executive summary** — 3–5 line plain-language take.
3. **Pros** — evidence-backed advantages.
4. **Cons** — limitations with "why it matters" explanation.
5. **Waiting periods** — table (benefit → period → page).
6. **Exclusions** — list with scope + page.
7. **Important conditions** — claim conditions, sub-limits, room-rent caps.
8. **Questions to Ask** — question + reason + source.
9. **Supporting clauses** — excerpt + page for each finding.
10. **Page references** — index of page numbers cited.
11. **Limitations** — what the analysis could not determine.
12. **Disclaimer** — not financial/legal advice; verify with provider.

## 3. Variants
- **Detailed PDF**: all 12 sections.
- **Short summary**: overview + Pros + Cons + Questions + disclaimer (1–2 pages).
- **Language selection**: render in chosen locale; terminology glossary for insurance terms.

## 4. Proposed implementation (target)
- Module: `backend/app/services/report/generator.py` using **ReportLab `platypus`**.
- Input: `ReportRequest { report_id, variant, language, findings, overview }`.
- Build `SimpleDocTemplate` → `Paragraph`/`Table`/`Spacer` flowables.
- Citations: each Pros/Cons/Question row includes a "Source: p.X" footnote.
- i18n: locale-specific strings + number/date formatting; keep insurance terms consistent.

## 5. Storage & versioning
- PDF bytes stored in object storage; metadata in `analysis_reports` + `report_versions`.
- New analysis or re-run creates a new `report_version` (immutable history).
- Download endpoint enforces owner scope + (optional) signed/expiring URL.

## 6. Security
- Reports contain user-uploaded policy data → treat as confidential.
- Access controlled by document/report ownership.
- For MCP delivery, prefer **expiring, scoped links** rather than public URLs.

## 7. Testing (Step 10)
- Golden synthetic policies → assert section presence, page-ref correctness, language rendering.
- Visual regression on PDF layout.
- Verify disclaimer + limitations always present.
