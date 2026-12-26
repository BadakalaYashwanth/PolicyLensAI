# ML Training Process (Step 5)

Reproduce with:

```bash
cd backend
.venv/bin/python -m ml.scripts.generate_dataset   # seeded fictional dataset
.venv/bin/python -m ml.scripts.validate_dataset   # leakage/structure checks
.venv/bin/python -m ml.training.train             # train, evaluate, save v1.0.0
```

## Candidates evaluated (same features, fair comparison)

Both candidates use **One-vs-Rest** wrappers over an identical feature union:
word TF-IDF (1–2 grams, `min_df=2`, sublinear) + character_wb TF-IDF
(3–5 grams, `min_df=2`, sublinear). Character n-grams help with spelling
variants ("hospitalisation") common in insurance text.

| Candidate | Estimator | Probabilities |
|---|---|---|
| A | One-vs-Rest Logistic Regression (`C=10`, balanced class weights, seed 42) | native |
| B | One-vs-Rest Linear SVM (`C=1.0`, balanced, seed 42) wrapped in `CalibratedClassifierCV` (3-fold) | calibrated |

**Pretrained transformer: not evaluated in Step 5**, deliberately. The
dataset is small (838 records) and templated; a transformer fine-tune would
add a multi-GB torch dependency for CPU inference while TF-IDF already
reaches ceiling on templated validation text. The inference service loads
whatever artifact `metadata.json` names, so a future transformer artifact
can replace this one without API changes. No model was trained from scratch;
no LLM is involved anywhere in Step 5.

## Selection protocol (no test leakage)

1. Train each candidate on **train only**; score on **validation**
   (macro-F1 primary).
2. Select the winner on validation alone.
3. Derive calibration (ECE) and the human-review threshold from the
   winner's **validation** predictions (see evaluation doc).
4. **Refit** the winner on train+validation (more data, same recipe).
5. Evaluate the refit model **once** on the held-out **test** split.
   Test data was never used for training, selection, thresholding, or
   entity-rule design (entity rules were fixed for concrete regex bugs —
   trailing-comma money spans, AGE span boundaries, multiword disease
   lexicon — then frozen before the reported test run).

Validation result: both candidates tied at macro-F1 **0.9895**
(micro-F1 0.9918). The tie was broken in favor of Logistic Regression
(native probabilities, simpler calibration story). Honest note: on
near-separable templated validation text the candidates are
indistinguishable; the test split (with unseen phrasings) is where they
would be expected to diverge, and it is reported for the selected model only.

## Artifact and versioning

- Artifact: `backend/ml/models/insurance-clause-classifier_v1.0.0.pkl`
  (joblib; pipeline + labels + review threshold + architecture tag).
- Metadata: `backend/ml/models/metadata.json` — model name/version,
  architecture, candidate scores, dataset version/sizes, label schema
  version, training timestamp (UTC), review threshold and its basis,
  validation ECE, full test evaluation, entity evaluation, dependency
  versions (scikit-learn), known limitations.
- Runtime loading is by metadata (`artifact` key), cached once per process.
  Missing/corrupt artifact ⇒ graceful `model_available=False` degradation.
- Model files are build artifacts: kept out of the public API surface and
  should not be committed to Git as source (see `.gitignore` guidance in
  the Step 5 report); the dataset + generator + training script are the
  reproducible source of truth.
- Retraining = rerun the three commands above with a version bump in
  `train.py` (`MODEL_VERSION`) after any dataset/schema change; record the
  change in `docs/development-log.md`.
