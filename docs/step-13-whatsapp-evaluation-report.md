# Step 13 — WhatsApp Evaluation Report

All numbers below are **measured from the test run** (`tests/test_step13.py`,
14 tests, DB queried directly after the final full-suite run). The Meta
HTTP transports were mocked via injectable transport functions — **no real
WhatsApp message was sent and no live delivery rate is claimed**, because no
Meta credentials exist in this environment (see
`step-13-whatsapp-provider-setup.md`). Live metrics require configuring a
Meta app + test number, then re-running the same flow against the real API.

## Measured outcomes (test database after the run)

| Metric | Measured |
|---|---|
| Deliveries recorded | 18 (18 confirmations created) |
| Tokens consumed | 13 of 18 (5 previews correctly never sent: expiry, agent-prepared ×2 paths, cross-user manipulation, Step 11 gating preview) |
| Send attempts reaching provider stage | 11 (13 consumed − 2 `provider_not_configured` short-circuits) |
| Media uploads succeeded | 9 of 11 attempts (81.8% — by test design: 1 forced auth failure, 1 forced 5xx) |
| Message submissions succeeded | 7 of 9 uploads (77.8% — by test design: 1 forced rejection `131030`, 1 forced timeout) |
| Failure handling accuracy | 6/6 forced failures recorded with exact `failure_reason` (`provider_auth_failed`, `provider_unavailable`, `provider_rejected`, `provider_timeout`, `provider_not_configured` ×2) and correct stage prefix (`media_upload:` / `message_submission:`) |
| Upload/message stage separation | Upload failures: message endpoint never called (asserted). Message failures: `provider_media_id` retained on the failed delivery (asserted) |
| Confirmed deliveries (webhook) | 1 delivered → then `read` (status progression + both timestamps set) |
| Webhook events stored | 5 (`sent`×2, `delivered`×1, `read`×1, `failed`×1); duplicate re-delivery deduped (`duplicate:true`); out-of-order `sent` after `delivered` correctly ignored |
| Invalid-signature webhooks rejected | 1/1 → HTTP 401, zero state change; GET handshake valid token 200 / wrong token 403 |
| Duplicate-send prevention | Token reuse → `confirmation_already_used`; idempotency-key replay returned original delivery with upload+message each called **exactly once** |
| Confirmation gating | send-before-confirm → `confirmation_required` on REST, MCP session, and agent-prepared paths (3/3) |
| Phone normalization | 6 valid forms normalized (incl. `+`, `00`, separators, US/UK/IN); 9 invalid forms rejected 422 (short, local-without-country-code, leading-zero, letters, >15 digits) |

## Submission-preparation timing (mocked transports)

20 end-to-end preparations (media upload + message payload build) for a
real 67,522-byte report with both transports stubbed: mean <0.1 ms
(p95 0.01 ms). This measures payload construction only. Real network +
Meta latency is unmeasured until credentials exist.

## Browser E2E (live stack, unconfigured provider)

`run_step13_checks.py`: **12/12 passed** — invalid-phone validation
error; preview shows normalized recipient, report ID, attachment,
24-hour-window messaging note, single-use/expiry note; Confirm & send
fails honestly with `provider_not_configured` (no fake success);
delivery history records the failed attempt with its reason; Retry
prefills the confirmed number. Screenshots `49–53` in `screenshots/`.

## Explicitly not measured / not claimed

- Live upload/submission success rates, confirmed-delivery/read rates,
  average sending time: require Meta credentials + a registered number.
  The code path is identical; only the two transport functions differ
  (real HTTPS multipart/JSON vs test stubs).
- §16 item "Evidence of a successful test message using an approved
  test number": **not producible in this environment** without a Meta
  app/number — stated plainly rather than simulated.
