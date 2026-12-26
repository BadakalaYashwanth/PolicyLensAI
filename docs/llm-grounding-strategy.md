# LLM Grounding Strategy (Step 6 §8)

## Honest starting point

No LLM provider was integrated in Steps 1–5 and no credentials exist in
this environment (none may be invented). Step 6 therefore ships a real,
tested explainer interface with a deterministic default and an optional
guarded provider path.

## Explainers (`insurance_analysis/llm_explainer.py`)

- **TemplateExplainer (default, `explanation_method="template"`)** —
  offline, deterministic. Builds summary/implications solely from the
  RuleResult's evidence-derived statement, per-category implication text,
  retrieved exception excerpts, and validation status. It cannot emit a
  value that is not in its input.
- **OpenAICompatibleExplainer (`explanation_method="llm"`)** — active
  only when `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` are all configured
  in the environment. Prompt `PROMPT_VERSION = "step6-hybrid-v1"` enforces
  the §8 rules (evidence-only, preserve exceptions, no invented terms,
  say when insufficient, no claim-outcome predictions).

## Guardrails beyond the prompt (§8: "do not rely on prompt instructions alone")

1. Output parsed as JSON and validated against a Pydantic schema
   (`ExplanationOut`); invalid ⇒ template fallback.
2. **Numeric-grounding guard:** every number-with-unit in the LLM output
   must appear in the supplied evidence/statement; invented amounts
   (tested with a mocked provider emitting `Rs.99,999`) ⇒ rejected,
   template fallback used.
3. Any provider/transport/parse exception ⇒ template fallback.
4. Findings with `validation_status=unsupported` never reach an explainer
   at all — they get the explicit insufficient-evidence text.
5. Prompt version + explainer name are persisted in finding confidence
   metadata (`confidence_metadata.prompt_version`, `explainer`).

## Inputs the explainer receives

Category, verbatim extracted value, evidence excerpts with page numbers,
retrieved exception excerpts, and the validation status — assembled by the
engine from stored rows only. The LLM (when enabled) never sees other
documents and never decides coverage; rules + validator decide what may
be explained.
