"""Explanation generation (Step 6 §8).

AUDIT NOTE: no LLM provider was integrated in earlier steps and no API
keys/credentials exist in this environment (and must not be invented).
Two explainers implement one interface:

- TemplateExplainer (default, offline, deterministic): builds explanations
  ONLY from validated evidence fields of the RuleResult. Always available,
  fully testable, cannot hallucinate values that are not in its input.
- OpenAICompatibleExplainer: used ONLY when LLM_API_KEY + LLM_BASE_URL +
  LLM_MODEL are configured via environment. Its output must pass JSON
  schema validation AND a numeric-grounding guard (any number in the
  output must appear in the supplied evidence); any failure falls back to
  the template explainer. Prompt instructions are never the only safeguard.

PROMPT_VERSION is recorded on every finding (confidence metadata).
"""

import json
import re

import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.services.insurance_analysis.rule_registry import RuleResult

PROMPT_VERSION = "step6-hybrid-v1"

_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{2,3})*(?:\.\d+)?\s*(?:%|days?|months?|years?|hours?)?", re.I)

_CATEGORY_IMPLICATIONS = {
    "coverage": "This describes where the policy says cover applies. Always read the full clause, including any conditions and exceptions stated with it.",
    "exclusion": "This describes something the policy does not pay for, or conditions under which payment is refused. Check whether an exception elsewhere in the policy changes this.",
    "waiting_period": "During a waiting period the policy generally does not pay for the affected treatment. The exact start date and what is excluded during the period should be confirmed in the clause.",
    "co_payment": "A co-payment reduces the amount the policy pays on affected claims. Confirm which treatments, members or ages it applies to before assuming it applies to every claim.",
    "deductible": "A deductible is an amount you bear before the policy pays on affected claims. Confirm how often it applies (per claim or per year) in the clause.",
    "room_rent_limit": "Room rent limits cap what the policy pays for the hospital room. Bills may be reduced proportionately if limits are exceeded — check the clause for how this is applied.",
    "sub_limit": "A sub-limit caps payment for the specific treatment or condition named, even if the overall sum insured is higher.",
    "claim_condition": "Claim conditions must be satisfied for a claim to be paid. Note any deadlines or documentation requirements carefully.",
    "missing_information": "This item could not be found in the extracted text. It may exist in a schedule, table or scanned page — verify it directly in the document before drawing any conclusion.",
}


class ExplanationOut(BaseModel):
    summary: str = Field(min_length=1)
    detailed_explanation: str = Field(min_length=1)


def _evidence_numbers(texts: list[str]) -> set[str]:
    numbers: set[str] = set()
    for t in texts:
        for m in _NUMBER_RE.finditer(t or ""):
            numbers.add(re.sub(r"\s+", "", m.group(0).lower()))
    return numbers


def _numbers_in(text: str) -> set[str]:
    return {re.sub(r"\s+", "", m.group(0).lower()) for m in _NUMBER_RE.finditer(text or "")}


class TemplateExplainer:
    name = "template"

    async def explain(
        self,
        result: RuleResult,
        validation_status: str,
        exception_excerpts: list[str],
    ) -> ExplanationOut:
        statement = result.statement or result.title
        implication = _CATEGORY_IMPLICATIONS.get(result.category, "")
        parts = [statement]
        if implication:
            parts.append(implication)
        if exception_excerpts:
            parts.append(
                "Related exception/limitation wording was also found in the policy — read it together with this clause: "
                + " ".join(f"“{e}”" for e in exception_excerpts[:2])
            )
        if validation_status in ("partially_supported", "requires_human_review", "conflicting"):
            parts.append(
                "Parts of this finding could not be fully verified from the extracted evidence, so it is flagged for human review."
            )
        if result.evidence_status == "not_found":
            parts.append(
                "Insufficient evidence was found in the extracted text for this item; no conclusion about the policy is drawn from its absence."
            )
        return ExplanationOut(
            summary=statement,
            detailed_explanation=" ".join(parts),
        )


class OpenAICompatibleExplainer:
    name = "llm"

    def __init__(self, *, api_key: str, base_url: str, model: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.fallback = TemplateExplainer()

    def build_prompt(self, result: RuleResult, validation_status: str, exception_excerpts: list[str]) -> str:
        evidence = "\n".join(
            f"- Page {ev.page_number}: {ev.excerpt}" for ev in result.evidence
        ) or "- (no supporting clause located)"
        exceptions = "\n".join(f"- {e}" for e in exception_excerpts) or "- (none retrieved)"
        return (
            "You explain insurance policy clauses to a layperson using ONLY the evidence below.\n"
            "Rules: never invent policy terms, coverage, exclusions, amounts or waiting periods; "
            "preserve exceptions and conditions; distinguish facts from interpretation; if evidence "
            "is insufficient, say so; do not predict claim approval or rejection.\n"
            f"Category: {result.category}\n"
            f"Extracted value (verbatim, may be null): {result.extracted_value}\n"
            f"Evidence validation status: {validation_status}\n"
            f"Policy evidence:\n{evidence}\n"
            f"Related exceptions:\n{exceptions}\n"
            'Respond with JSON only: {"summary": "...", "detailed_explanation": "..."}'
        )

    async def explain(
        self,
        result: RuleResult,
        validation_status: str,
        exception_excerpts: list[str],
    ) -> ExplanationOut:
        try:
            prompt = self.build_prompt(result, validation_status, exception_excerpts)
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0,
                    },
                )
                resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = ExplanationOut.model_validate(json.loads(content))
            # Numeric-grounding guard: invented numbers -> reject + fallback.
            evidence_texts = [ev.excerpt for ev in result.evidence] + exception_excerpts + [result.statement]
            allowed = _evidence_numbers(evidence_texts)
            produced = _numbers_in(parsed.summary + " " + parsed.detailed_explanation) - {
                "1",  # page references etc. are generic
            }
            if produced - allowed:
                return await self.fallback.explain(result, validation_status, exception_excerpts)
            return parsed
        except Exception:  # noqa: BLE001 - any provider/parse failure falls back safely
            return await self.fallback.explain(result, validation_status, exception_excerpts)


def get_explainer():
    """Template explainer unless a fully configured LLM provider exists."""
    settings = get_settings()
    api_key = getattr(settings, "llm_api_key", "") or ""
    base_url = getattr(settings, "llm_base_url", "") or ""
    model = getattr(settings, "llm_model", "") or ""
    if api_key and base_url and model:
        return OpenAICompatibleExplainer(api_key=api_key, base_url=base_url, model=model)
    return TemplateExplainer()
