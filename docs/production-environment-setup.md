# PolicyLens AI — Production Environment Setup (Step 16 §3, §10)

## 1. Principles

- **Dev/prod separation:** local development uses `backend/.env` (git-ignored,
  never committed) or shell env; production values live **only** in the host
  platform's secret manager / service env settings. There is no production
  `.env` file in the repo.
- **Safe template:** `backend/.env.example` (rewritten complete in Step 16)
  and `frontend/.env.example` contain placeholders only (`change-me`,
  empty keys). No real secret exists anywhere in the workspace tree.
- **No backend secrets in the frontend:** the browser only ever sees
  `NEXT_PUBLIC_API_BASE_URL=/api/v1` (same-origin) and
  `NEXT_PUBLIC_MAX_UPLOAD_MB`. `BACKEND_INTERNAL_URL` is read by the
  Next.js **server** rewrite at runtime; it is not a `NEXT_PUBLIC_` var and
  is never sent to the browser.
- **Startup validation:** `ENVIRONMENT=production` + weak/absent
  `JWT_SECRET` (< 32 chars or the dev default) **fails fast at startup**
  (`app/core/config.py` model validator) and the OpenAPI/docs UI is
  disabled (`app/main.py`). Other required vars are validated by the
  platform checklist below (fail-fast on everything remains a noted
  improvement — see readiness review, Medium §4.5).

## 2. Variable inventory

Pydantic `Settings` maps env names 1:1 (upper-cased field names);
`backend/.env.example` documents each group. Summary:

| Group | Vars | Prod guidance |
|---|---|---|
| Mode | `ENVIRONMENT=production` | Required so guardrails engage |
| DB | `DATABASE_URL` | Supabase pooler URL `postgresql+asyncpg://…:6543/…?prepared_statement_cache_size=0` |
| Auth | `JWT_SECRET` (≥32 random chars; **same value on API + MCP**), `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `AUTH_RATE_LIMIT` | Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| Uploads/storage | `MAX_UPLOAD_MB=10`, `STORAGE_ROOT`, `MAX_PAGES`, timeouts, OCR flags | `STORAGE_ROOT` on persistent disk/object storage path |
| CORS | `CORS_ORIGINS=https://<frontend-domain>` (exact origin, comma-separated, **no `*`**) | Browser calls go through the Next rewrite (same-origin), so CORS mainly guards direct API access |
| LLM (optional) | `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Leave empty for deterministic template mode (default; no external calls) |
| Email | `RESEND_API_KEY`, `EMAIL_FROM` (verified domain), `RESEND_WEBHOOK_SECRET`, TTLs/timeouts | Empty key ⇒ `provider_not_configured`, previews still work |
| WhatsApp | `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, template vars | Official Meta Cloud API only; empty token ⇒ no send attempted |
| MCP | `MCP_TRANSPORT=streamable-http`, `MCP_PORT`, `MCP_HTTP_PATH=/mcp`, rate/body caps | `MCP_LOCAL_USER_ID` must stay **empty** in deployed mode |

Frontend (Vercel env): `NEXT_PUBLIC_API_BASE_URL=/api/v1`,
`BACKEND_INTERNAL_URL=https://<api-host>`, `NEXT_PUBLIC_MAX_UPLOAD_MB=10`
(must equal backend `MAX_UPLOAD_MB`).

## 3. Cookies / HTTPS / headers

- Transport: HTTPS everywhere (automatic on Vercel/Render/Railway/Fly);
  set `CORS_ORIGINS` to the `https://` frontend origin.
- Auth tokens: Bearer JWTs (currently stored in browser `localStorage` by
  the frontend — known Medium item, see readiness review §4). No token is
  ever placed in a URL.
- Frontend security headers are set in `next.config.mjs` (verified live in
  the Step 16 production build): `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`,
  `Permissions-Policy: camera=(), microphone=(), geolocation=()`,
  `poweredByHeader: false`.
- **At domain configuration time** also set at the edge:
  `Content-Security-Policy` (default-src 'self' etc., tuned to the deployed
  asset origins) and `Strict-Transport-Security`. Frame-ancestors was
  deliberately not set in-app because it would break the sandboxed preview
  iframe used in development; set `frame-ancestors 'self'` at the edge for
  the public domain.

## 4. Secrets handling rules

- Rotate any credential ever pasted into chat/logs; the only secrets used
  in this workspace are the well-known local dev defaults (`dev-only-change-me`),
  which production refuses to start with.
- Webhook secrets (`RESEND_WEBHOOK_SECRET`, `WHATSAPP_APP_SECRET`,
  `WHATSAPP_WEBHOOK_VERIFY_TOKEN`) are verified on every callback
  (HMAC/Svix) — set them before enabling providers.
- Never commit `.env` (covered by the planned `.gitignore` when the repo is
  initialised — provisioning step 1 in
  `production-deployment-architecture.md`).

## 5. Domain / DNS / webhook URLs (pending provisioning)

| Item | Value at launch |
|---|---|
| Frontend | `https://<domain>` (Vercel project domain or custom domain) |
| API | `https://api.<domain>` (backend host) → set as Vercel `BACKEND_INTERNAL_URL` |
| MCP | `https://mcp.<domain>/mcp` (separate service, same env) |
| Resend webhook | `https://api.<domain>/api/v1/webhooks/resend` (route per Step 12) |
| Meta webhook | `https://api.<domain>/api/v1/webhooks/whatsapp` (per Step 13) |

No domain was purchased or attached in Step 16; DNS/HTTPS steps are manual
actions requiring approval of any domain cost.
