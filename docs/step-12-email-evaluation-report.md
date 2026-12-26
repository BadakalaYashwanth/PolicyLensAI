# Step 12 — Email Evaluation Report

All numbers below are **measured from the test run** (`tests/test_step12.py`,
11 tests, DB queried directly after the run). The provider HTTP transport
was mocked — **no real email was sent and no live delivery rate is claimed**,
because no Resend credentials exist in this environment (see
`step-12-email-provider-setup.md`). Live metrics require configuring a key
and a verified domain, then re-running the same flow against the real API.

## Measured outcomes (test database after the Step 12 test run)

| Metric | Measured |
|---|---|
| Deliveries recorded | 14 (14 confirmations created) |
| Tokens consumed | 10 of 14 (4 previews correctly never sent: expiry, cross-user, agent-prepared, idempotency-second-preview) |
| Provider submissions (mocked transport) | 10 |
| Accepted by provider | 6 of 10 submission attempts (60% — by test design: 4 attempts were forced failures) |
| Failure handling accuracy | 4/4 forced provider failures recorded with the exact expected `failure_reason` (`provider_auth_failed`, `provider_rejected`, `provider_timeout`, `provider_not_configured`) |
| Confirmed deliveries (webhook) | 1 (`email.delivered` → status `delivered` + `delivered_at`) |
| Bounces processed | 1 (`email.bounced` → `bounced`) |
| Provider failure events processed | 1 (`email.failed` → `failed/provider_failed_event`) |
| Webhook events stored | 3 unique (duplicate delivery event correctly deduped — 4th POST returned `duplicate:true`) |
| Invalid-signature webhooks rejected | 1/1 → HTTP 401 |
| Duplicate-send prevention | Token reuse → `confirmation_already_used`; idempotency-key replay returned the original delivery with **exactly 1** provider call |
| Confirmation gating | send-before-confirm → `confirmation_required` (REST, MCP, and agent-prepared cases) — 3/3 paths |

## Submission-preparation timing (mocked transport)

20 preparations of a real 67,522-byte report (90,032 base64 chars) via
`submit_to_provider` with the transport stubbed:

- mean **0.18 ms**, p50 0.14 ms, p95 0.31 ms, max 0.49 ms

This measures payload construction/encoding only. Real network +
provider latency is unmeasured until credentials exist.

## Browser E2E (live stack, unconfigured provider)

`run_step12_checks.py`: **8/8 passed** — preview shows recipient,
attachment and single-use/expiry note; Confirm & send fails honestly
with `provider_not_configured` (no fake success); delivery history
records the failed attempt; Retry prefills the form with the original
recipient. Screenshots `45–48` in `screenshots/`.

## Explicitly not measured / not claimed

- Live provider acceptance rate, confirmed-delivery rate, bounce rate:
  require `RESEND_API_KEY` + verified domain. The code path is identical;
  only `_post_to_provider` differs (real HTTPS vs test stub).
- §15 item "Evidence of a successful test email": **not producible in
  this environment** without credentials — stated plainly rather than
  simulated.
