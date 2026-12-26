# Step 15 — Known issues & defect register

## Defects found and fixed in Step 15

| ID | Sev | Defect | Root cause | Fix | Regression test |
|---|---|---|---|---|---|
| D1 | High | Deductible/sub-limit explanations stated truncated amounts (`Rs.10,000` → "Rs.1"; `Rs.50,000` → "Rs.5") | Money regex `\d(?:,\d{2,3})*` in `ml/inference/entities.py` stopped at the second digit when ≥2 digits preceded the first comma | Regex → `\d+(?:,\d+)*` (full verbatim amount). Entity F1 on labelled test set rose 0.7446 → 0.8738 | `test_money_entity_full_amounts`, `test_deductible_and_sublimit_amounts_not_truncated` |
| D2 | Med-High | Assistant answered an excluded expense with the coverage headline ("The policy states coverage…") | Coverage composer template ignored the top clause's exclusion nature | `_clause_is_exclusion` guard + exclusion sentence + translation template row | `test_excluded_expense_not_answered_as_covered` (+ Telugu template verified) |
| D3 | Medium | CORS preflight would fail cross-origin for `PATCH /auth/me/language` and `Idempotency-Key` (production blocker) | `allow_methods`/`allow_headers` too narrow in `main.py` | Added PATCH/PUT + Idempotency-Key | `test_cors_preflight_patch_and_idempotency_header` |
| D4 | Medium | JWT secret defaulted to a well-known value with no startup guard; API docs exposed everywhere | Dev-default secret in settings | Production refuses dev/short (<32) secret; docs UI off in production; warning otherwise (`ENVIRONMENT` setting, shared by API+MCP) | `test_jwt_production_guardrail` |
| D5 | Medium | Upload route read unbounded files into memory before size validation | `await file.read()` before checks | `file.size` pre-check + bounded read (limit+1) | `test_upload_attacks` (413 path) |
| D6 | Medium | `python-multipart 0.0.20`, `PyJWT 2.10.1` had published advisories | Stale pins | Bumped to `0.0.31` / `2.15.0` in `requirements.txt` | pip-audit clean for both; auth tests pass |
| D7 | High | Phantom findings stating "co-payment of **None**" (also possible for room-rent/sub-limit) when a labelled clause lacked the value entity | Rules interpolated `first_entity_value(...)` without None guard (waiting/coverage rules were already guarded) | Verbatim text fallbacks + skip valueless results (`rules/common.py`, copayment/room_rent/sublimit rules) | `test_rule_value_text_fallbacks`, `test_no_none_values_in_findings` |

## Known issues remaining (not fixed in Step 15, with rationale)

| ID | Sev | Issue | Status / plan |
|---|---|---|---|
| K1 | High (deploy gate) | Starlette 0.41.3 carries multiple advisories (fixes at ≥0.47.2); pinned by `mcp==1.30.0` (`starlette<0.42`) + `fastapi==0.115.6` compatibility (Step 11 finding) | **Blocking for Step 16**: coherent upgrade of fastapi + mcp + starlette with full MCP regression, or explicit risk acceptance. Not attempted mid-audit: framework cascade needs its own verified change. |
| K2 | Medium (deploy gate) | Next.js 14.2.21 flagged critical: dev-server origin-verification info exposure; plus postcss (high), glob (high), minimatch (moderate) build-toolchain advisories | Fix requires Next major upgrade (`npm audit fix --force` → next@16). Production serving (`next build`/`next start`, Vercel) is not the dev server, but upgrade is a Step 16 gate with full frontend regression. `npm audit fix` (non-breaking) resolved nothing — recorded honestly. |
| K3 | Low | Pillow 13.0.0 CVE-2026-137940 (no upstream fix; 13.0.0 is latest). pytest 8.3.4 → 9.0.3 available (test-only dependency) | Monitor Pillow; bump pytest when convenient (check pytest-asyncio compat first). |
| K4 | Low | Indic-language PDFs: visual rendering correct, but embedded-font ToUnicode mapping garbles some conjuncts on text extraction/copy-paste (WeasyPrint subsetting) | Accept for now; revisit if screen-reader/copy fidelity becomes a requirement. Verified visually (`screenshots/step15-report-te-p1.png`). |
| K5 | Info | JWT kept in browser `localStorage` (SPA tradeoff); service-layer `assert` invariants (bandit B101, low); short dev secrets now warn via PyJWT (production guardrail D4 covers real deployments) | Documented tradeoffs; httpOnly-cookie session is a future architecture option, not a Step 16 blocker. |
| K6 | Info (Step 14 carry-over) | Partial i18n coverage: Policy Overview values, finding why/risk text, status badges, report-section UI labels remain English; free-text MT needs an LLM credential; **no native-speaker review** of templates/glossary | Honest `fallback_english` everywhere else; quality claims explicitly not made. |
| K7 | Info | OCR unavailable on this host (Tesseract not installable non-root since Step 4) — scanned PDFs land in `needs_ocr`/`review_required` | Deployment hosts must either install Tesseract or accept the review flow (Step 16 checklist). |
| K8 | Info | Numeric-intent assistant answers can be `partially_supported` when own-doc evidence lacks the asked value (Step 8 design: numeric intents exempt from subject guard) | **Not a leak/fabrication** — no value is asserted without evidence (verified). Documented behaviour. |

## Behavioural notes (verified, not defects)

- Malformed (non-UUID) ids → clean 404, never 500.
- Expired confirmations → 409 `confirmation_expired`; reused → 409
  `confirmation_already_used`; webhook replays → safe no-ops.
- Failed LangGraph nodes mark the run `failed` with an error message.
