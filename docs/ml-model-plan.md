# ML Model Plan — PolicyLens AI

> 10 ML capabilities for clause-level insurance understanding. No models trained in Step 1. Evaluate Scikit-learn vs Hugging Face Transformers. **Confidence is a model signal, never proof of policy accuracy.**

## 1. Framework evaluation

| Aspect | Scikit-learn | Hugging Face Transformers |
|--------|--------------|---------------------------|
| Best for | Shallow text classification, TF-IDF + linear models, fast baselines | Sequence labeling (NER), context-aware classification, multilingual |
| Training cost | Very low | Medium–high (fine-tune) |
| Data needs | Hundreds–thousands labeled clauses | Thousands+ for fine-tune; pretrained zero-shot possible |
| Multilingual | Weak (needs translated/aligned data) | Strong (multilingual pretrained encoders) |
| Recommendation | **Use for v1 baselines** (classification 1–9) | **Use for entity extraction (9–10)** and where context matters |

**Strategy**: Ship TF-IDF + `LogisticRegression`/`LinearSVC` baselines first (fast, interpretable, calibratable). Move high-value tasks (entity extraction, important-condition detection) to fine-tuned `bert-base-multilingual` / `XLM-RoBERTa` when labeled data accumulates. Use `sentence-transformers` for embeddings (separate from classifier training).

## 2. Capabilities

### 1. Insurance clause classification
- **Input**: clause text (+ page/section metadata).
- **Output**: label ∈ {coverage, benefit, exclusion, waiting_period, restriction, copayment, deductible, generic, other}.
- **Model**: TF-IDF + LinearSVC (v1); XLM-RoBERTa (v2).
- **Training data**: labeled clauses from synthetic + (later) real policies.
- **Metrics**: per-class Precision/Recall/F1, macro-F1.
- **Confidence**: `decision_function` → calibrated probability (Platt/Isotonic).
- **Limits**: ambiguous clauses; overlapping types → route to `Requires review`.

### 2. Coverage classification
- **Input**: clause + policy context. **Output**: covered / not-covered / conditional.
- **Model**: classifier on top of clause embedding. **Metrics**: F1, confusion matrix.
- **Limits**: "conditional" needs rule engine to resolve conditions.

### 3. Benefit identification
- **Input**: clause. **Output**: benefit span + type (e.g., cashless, bonus).
- **Model**: sequence tagging (Transformers) or regex+classifier hybrid.
- **Limits**: implicit benefits may be missed → flag `Partially supported`.

### 4. Exclusion identification
- **Input**: clause. **Output**: exclusion span + scope.
- **Model**: classifier + NER. **Metrics**: recall-critical (missing exclusion is high-cost).
- **Limits**: negations ("not covered unless…") need syntactic handling.

### 5. Waiting period identification
- **Input**: clause. **Output**: {has_waiting_period: bool, duration_months, applies_to}.
- **Model**: regex/number parsing + classifier; NER for durations.
- **Limits**: relative phrasing ("30 days from inception") needs date math.

### 6. Restriction identification
- **Input**: clause. **Output**: restriction type + target (room rent, sub-limit, etc.).
- **Model**: multi-label classifier. **Limits**: compound restrictions.

### 7. Co-payment identification
- **Input**: clause. **Output**: {has_copay: bool, percent, conditions}.
- **Model**: NER + regex for percentages. **Limits**: tiered co-pay.

### 8. Deductible identification
- **Input**: clause. **Output**: {has_deductible: bool, amount, scope}.
- **Model**: NER + regex for currency. **Limits**: per-claim vs per-year.

### 9. Entity extraction
- **Input**: clause. **Output**: spans (insurer, sum_insured, tenure, diseases, limits).
- **Model**: `xlm-roberta-base` fine-tune (token classification). **Metrics**: span F1.
- **Limits**: inconsistent formatting across insurers.

### 10. Important condition identification
- **Input**: clause + policy. **Output**: importance score + reason.
- **Model**: classifier trained on reviewer-labeled "important" clauses.
- **Limits**: subjectivity → keep human-review flag.

## 3. Confidence handling (all capabilities)
- Calibrate probabilities (prefer Isotonic for text classifiers).
- Thresholds per capability (e.g., exclusion recall prioritized → lower threshold, more `Requires review`).
- Below threshold → `evidence_status = Requires review`, surfaced (not auto-finalized).
- **Never** display confidence as "this is definitely in the policy."

## 4. Data & ethics
- Use **fictional/synthetic** policies for Step 5 development; real policies only with owner consent.
- Avoid leaking PII from uploaded documents into training sets.

## 5. Evaluation hooks
- Store each prediction with `run_id`, `model_version`, `confidence` in `ml_execution_records` (see database-change-plan.md) for later calibration & audit.
