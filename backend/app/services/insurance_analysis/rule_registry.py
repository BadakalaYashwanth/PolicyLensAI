"""Rule registry (Step 6 §4-5).

Each RuleDef names a deterministic rule. Rule functions receive the
AnalysisContext and return RuleResults for matches only; the executor
records `not_matched` executions for rules that return nothing.
"""

from dataclasses import dataclass
from typing import Callable

from app.services.insurance_analysis.context import AnalysisContext


@dataclass
class EvidenceRef:
    clause_id: str
    page_number: int
    excerpt: str


@dataclass
class RuleResult:
    rule_id: str
    category: str
    status: str  # matched | insufficient_evidence | requires_review | conflicting_evidence
    title: str
    extracted_value: str | None
    evidence_status: str  # explicitly_stated | derived | partially_supported | not_found | ambiguous | conflicting
    evidence: list[EvidenceRef]
    clause_id: str | None = None
    page_number: int | None = None
    requires_review: bool = False
    detail: dict | None = None
    # Factual, template-free statement built from evidence (explainer input).
    statement: str = ""


@dataclass
class RuleDef:
    rule_id: str
    category: str
    description: str
    evaluate: Callable[[AnalysisContext], list[RuleResult]]


REGISTRY: list[RuleDef] = []


def rule(rule_id: str, category: str, description: str):
    def decorator(fn):
        REGISTRY.append(RuleDef(rule_id, category, description, fn))
        return fn

    return decorator


def all_rules() -> list[RuleDef]:
    return list(REGISTRY)
