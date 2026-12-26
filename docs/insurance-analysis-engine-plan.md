# Insurance Analysis Engine Plan — PolicyLens AI

> Deterministic rule engine layered with ML + RAG. Rules operate ONLY on extracted, evidence-backed data. **Missing information is never interpreted as coverage or exclusion.**

## 1. Guiding principles
1. **Evidence-first**: every rule output references a clause (page + excerpt).
2. **No inference from absence**: if a field is missing, status = `Not found` / `Requires review`, never assumed present/absent.
3. **Explainability**: rules are versioned, human-readable, and unit-tested.
4. **Composability**: rules consume structured fields (stage 4) + ML labels (stage 5); RAG supplies exact excerpts.

## 2. Rule categories

| # | Category | Rule examples |
|---|----------|---------------|
| 1 | Coverage conditions | Map covered items → conditions; flag unmet/conditional. |
| 2 | Exclusions | Aggregate exclusion spans → exclusion list w/ scope. |
| 3 | Waiting periods | List per-benefit waiting periods; flag pre-existing disease clauses. |
| 4 | Co-payment | Compute effective co-pay %; note tiers. |
| 5 | Deductibles | List deductible amounts/scope. |
| 6 | Room rent limits | Detect caps (e.g., "1% of sum insured"); flag impact. |
| 7 | Sub-limits | Itemize sub-limits (e.g., maternity, cataract). |
| 8 | Claim conditions | Required docs, notice periods, claim windows. |
| 9 | Policy duration | Inception/expiry, renewal, grace period, auto-renewal. |

## 3. Rule representation (proposed)
```python
class Rule(BaseModel):
    id: str                 # e.g. "R-WAITING-001"
    category: str
    description: str
    applies_when: Callable[[PolicyFields, Classifications], bool]
    produce: Callable[..., Finding]
    version: str
```
- Rules live in `backend/app/services/rules/` as versioned modules.
- Each produces a `Finding` (see evidence-validation-plan.md).

## 4. Integration with other layers
- **ML**: rule engine uses ML labels as *inputs* but applies deterministic logic; disagreements → `Requires review`.
- **RAG**: before finalizing a finding, engine requests the exact clause excerpt + page via retrieval to attach evidence.
- **LLM**: receives rule findings + evidence to *explain*, not to *decide*.

## 5. Pros/Cons derivation (rules perspective)
- **Pros** candidate = presence of strong coverage/benefits/additional features *with evidence*.
- **Cons** candidate = exclusions, waiting periods, co-pay, deductibles, room-rent caps, sub-limits, claim friction — each with an explanation of *why it matters* for a typical buyer.
- **Neutral stance**: a restriction is only a "Con" if materially limiting; otherwise noted as a standard term. LLM explains significance; rule supplies the fact.

## 6. Outputs
- `rule_findings[]` → fed to Evidence Validation → LLM → Pros/Cons/Questions.
- Each finding carries `evidence_status` and `human_review_requirement` flags.

## 7. Testing (Step 6)
- Unit-test each rule against fictional policies (positive/negative/edge).
- Golden dataset of synthetic policies with known answers.
- Regression suite on rule version bumps.
