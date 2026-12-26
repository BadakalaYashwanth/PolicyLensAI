# Evaluation Strategy — PolicyLens AI

> Test methodology and metrics. **No accuracy metrics are fabricated.** Initial testing uses **fictional/synthetic** insurance documents. Numbers are collected only when runs exist (Steps 5–15).

## 1. ML evaluation
- **Metrics**: Precision, Recall, F1, confusion matrix, per-class evaluation, confidence calibration (reliability curve, ECE).
- **Method**: held-out labeled set of synthetic clauses; per-capability stratification.
- **Calibration**: Isotonic/Platt; monitor calibration drift across model versions via `ml_execution_records`.

## 2. Insurance analysis evaluation
- **Pros accuracy**: human-rated correctness of claimed advantages vs policy.
- **Cons accuracy**: same for limitations.
- **Clause evidence accuracy**: % of findings whose excerpt truly supports the claim.
- **Unsupported finding rate**: % of findings flagged `Not found`/`Partially supported` correctly.
- **Missing condition detection**: recall on intentionally hidden clauses in test docs.

## 3. RAG evaluation
- **Recall@K, Precision@K, MRR**: retrieval of correct clause for a query.
- **Citation accuracy**: returned `page_number`/`clause_id` matches gold.
- **Evidence relevance**: human rating of excerpt usefulness.

## 4. LLM evaluation
- **Factual consistency**: claim-vs-evidence contradiction rate (NLI/LLM-judge).
- **Evidence support**: % responses citing a real excerpt+page.
- **Explanation clarity**: human rating (simple-language comprehension).
- **Question relevance**: follow-up answers on-topic.
- **Unsupported answer rate**: % answers with no/incorrect evidence (must be ≈0 for factual claims).

## 5. MCP evaluation
- **Successful email delivery**: provider-confirmed sends in test env.
- **Successful WhatsApp delivery**: provider/webhook-confirmed.
- **Unauthorized access rejection**: cross-user `report_id` attempts blocked.
- **Invalid recipient handling**: bad email / non-E.164 number rejected pre-call.
- **Duplicate delivery prevention**: idempotency keys prevent resends.
- **Delivery status verification**: webhook/status reconciliation.

## 6. Test data & harness
- Build a **synthetic policy generator** (fictional insurer names, varied clause styles) with gold answers for each metric.
- Store results in `evaluation_records` for trend tracking.
- Never evaluate on real user documents without consent.

## 7. Gates (example thresholds to set later)
- Pros/Cons evidence accuracy ≥ target (TBD after baseline).
- Unsupported answer rate below strict cap.
- Calibration ECE below tolerance.
- All MCP security tests pass.
