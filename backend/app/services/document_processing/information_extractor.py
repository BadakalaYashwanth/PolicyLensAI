"""Deterministic insurance information extraction (Step 4 §10).

Label/regex rules over segmented clauses only — no LLM, no guessing.
Every found value carries the clause text it came from, its page, and the
extraction method. Core fields that are not found are still represented
with value=NULL / validation_status='not_found', so absence is explicit and
is never converted into a claim (e.g. "no co-payment").
"""

import re
from dataclasses import dataclass

from app.services.document_processing.clause_segmenter import ClauseDraft

AMOUNT = r"(?:₹|Rs\.?|INR)?\s*\d[\d,]*(?:\.\d{1,2})?"
DATE = (
    r"(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})"
)

CORE_FIELDS = [
    "insurer", "policy_name", "policy_number", "policy_type", "policyholder_name",
    "insured_members", "policy_start_date", "policy_end_date", "premium_amount",
    "sum_insured", "policy_term", "renewal_information",
    "hospitalization_coverage", "pre_hospitalization_coverage",
    "post_hospitalization_coverage", "daycare_procedures", "ambulance_coverage",
    "maternity_coverage", "newborn_coverage", "additional_benefits",
    "initial_waiting_period", "pre_existing_waiting_period",
    "specific_disease_waiting_periods", "copayment_percentage",
    "deductible_amount", "room_rent_limit", "icu_limit", "disease_sub_limits",
    "exclusions", "claim_notification_requirements", "required_documents",
    "cashless_conditions", "reimbursement_conditions", "claim_submission_deadline",
    "grievance_contact",
]


@dataclass
class FieldDraft:
    field_name: str
    value: str | None
    data_type: str = "string"
    original_text: str | None = None
    page_number: int | None = None
    clause_index: int | None = None  # index into clause drafts (id bound at save)
    extraction_method: str = "regex"
    confidence: float | None = None  # deterministic rules: no calibrated probability
    validation_status: str = "extracted"


def _snippet(text: str, limit: int = 500) -> str:
    text = " ".join(text.split())
    return text[:limit] + ("…" if len(text) > limit else "")


def _label_value(clauses, labels: list[str], capture: str = r"(.+?)(?:\.|$)", limit_clauses: int = 40):
    """Find first label-based capture; return distinct matches for review logic."""
    matches: list[tuple[str, int]] = []
    pattern = re.compile(
        r"(?:"
        + "|".join(re.escape(l) for l in labels)
        + r")\s*[:\-—]?\s*(?:of\s+|is\s+)?"
        + capture,
        re.I,
    )
    for idx, clause in enumerate(clauses[:limit_clauses]):
        m = pattern.search(clause.normalized_text)
        if m:
            value = m.group(1).strip().strip(" :-.")
            # Reject degenerate captures (e.g. a bare "." after the word
            # "insurer" inside a sentence) — a real label value has content.
            if len(value) >= 2 and any(ch.isalnum() for ch in value):
                matches.append((value, idx))
    return matches


def _amount_after(labels: list[str], clauses):
    return _label_value(clauses, labels, capture=rf"({AMOUNT})")


def extract_fields(clauses: list[ClauseDraft]) -> list[FieldDraft]:
    found: dict[str, FieldDraft] = {}

    def add_scalar(name: str, matches: list[tuple[str, int]], data_type: str = "string"):
        if not matches or name in found:
            return
        value, idx = matches[0]
        clause = clauses[idx]
        distinct = {v for v, _ in matches}
        found[name] = FieldDraft(
            field_name=name,
            value=value,
            data_type=data_type,
            original_text=_snippet(clause.normalized_text),
            page_number=clause.page_number,
            clause_index=idx,
            validation_status="needs_review" if len(distinct) > 1 else "extracted",
        )

    def add_snippet(name: str, predicate, data_type: str = "string"):
        if name in found:
            return
        for idx, clause in enumerate(clauses):
            if predicate(clause):
                found[name] = FieldDraft(
                    field_name=name,
                    value=_snippet(clause.normalized_text, 300),
                    data_type=data_type,
                    original_text=_snippet(clause.normalized_text),
                    page_number=clause.page_number,
                    clause_index=idx,
                )
                return

    # --- Policy information (label rules) ---
    # Note: bare "Insurer" is deliberately NOT a label — it appears inside
    # ordinary sentences ("approved by the insurer") and would mis-capture.
    add_scalar("insurer", _label_value(clauses, ["Insurance Company", "Insurance Provider", "Issued by"]))
    add_scalar("policy_name", _label_value(clauses, ["Policy Name", "Plan Name", "Product Name", "Policy Title"]))
    add_scalar("policy_number", _label_value(clauses, ["Policy Number", "Policy No"], capture=r"([A-Za-z0-9][A-Za-z0-9/\-]{3,})"))
    add_scalar("policy_type", _label_value(clauses, ["Policy Type", "Type of Policy"]))
    add_scalar("policyholder_name", _label_value(clauses, ["Policyholder Name", "Name of the Policyholder", "Name of the Insured", "Insured Person Name"]))
    add_scalar("insured_members", _label_value(clauses, ["Insured Members", "Members Covered", "Covered Persons", "Insured Person"]))
    add_scalar("policy_start_date", _label_value(clauses, ["Policy Start Date", "Start Date", "Inception Date"], capture=rf"({DATE})"), "date")
    add_scalar("policy_end_date", _label_value(clauses, ["Policy End Date", "End Date", "Expiry Date", "Policy Expiry"], capture=rf"({DATE})"), "date")
    add_scalar("premium_amount", _amount_after(["Premium", "Total Premium", "Premium Amount"], clauses), "money")
    add_scalar("sum_insured", _amount_after(["Sum Insured", "Sum Assured", "Coverage Amount", "Total Sum Insured"], clauses), "money")
    add_scalar("policy_term", _label_value(clauses, ["Policy Term", "Term of Policy", "Policy Period"]))

    # --- Waiting periods / restrictions (targeted patterns) ---
    waiting = _label_value(
        clauses,
        ["Initial Waiting Period"],
        capture=r"(\d+\s*(?:days?|months?|years?))",
    )
    if not waiting:
        waiting = [
            (f"{m.group(1)} {m.group(2)}", idx)
            for idx, c in enumerate(clauses)
            if (m := re.search(r"waiting period of\s+(\d+)\s*(days?|months?|years?)", c.normalized_text, re.I))
        ]
    add_scalar("initial_waiting_period", waiting, "duration")

    def has(text: str, *words: str) -> bool:
        lowered = text.lower()
        return any(w in lowered for w in words)

    add_snippet("pre_existing_waiting_period", lambda c: has(c.normalized_text, "pre-existing", "pre existing") and has(c.normalized_text, "waiting", "covered after", "covered only"))
    add_snippet("specific_disease_waiting_periods", lambda c: c.category == "waiting_period" and not has(c.normalized_text, "pre-existing", "pre existing"))

    copay_matches: list[tuple[str, int]] = []
    for idx, clause in enumerate(clauses):
        m = re.search(r"(\d+(?:\.\d+)?\s*%)\s*(?:co-?pay|co-pay)", clause.normalized_text, re.I) or re.search(
            r"co-?pay\w*[^.\d]{0,40}?(\d+(?:\.\d+)?\s*%)", clause.normalized_text, re.I
        )
        if m:
            copay_matches.append((m.group(1).replace(" ", ""), idx))
    add_scalar("copayment_percentage", copay_matches, "percent")

    add_scalar("deductible_amount", _amount_after(["Deductible"], clauses), "money")
    add_snippet("room_rent_limit", lambda c: has(c.normalized_text, "room rent"))
    add_snippet("icu_limit", lambda c: has(c.normalized_text, "icu", "intensive care") and has(c.normalized_text, "limit", "up to", "covered", "charges"))
    add_snippet("disease_sub_limits", lambda c: has(c.normalized_text, "sub-limit", "sublimit", "sub limit"))

    # --- Coverage keywords (snippet evidence) ---
    add_snippet("hospitalization_coverage", lambda c: has(c.normalized_text, "hospitalisation", "hospitalization") and has(c.normalized_text, "covered", "payable", "expenses"))
    add_snippet("pre_hospitalization_coverage", lambda c: has(c.normalized_text, "pre-hospital", "pre hospital"))
    add_snippet("post_hospitalization_coverage", lambda c: has(c.normalized_text, "post-hospital", "post hospital"))
    add_snippet("daycare_procedures", lambda c: has(c.normalized_text, "day-care", "day care", "daycare"))
    add_snippet("ambulance_coverage", lambda c: has(c.normalized_text, "ambulance"))
    add_snippet("maternity_coverage", lambda c: has(c.normalized_text, "maternity"))
    add_snippet("newborn_coverage", lambda c: has(c.normalized_text, "newborn", "new born"))
    add_snippet("additional_benefits", lambda c: c.category == "benefit" and has(c.normalized_text, "additional benefit", "add-on", "addon", "optional"))

    # --- Renewal / claims keywords (snippet evidence) ---
    add_snippet("renewal_information", lambda c: has(c.normalized_text, "renewal") and has(c.normalized_text, "notice", "before", "days", "renew"))
    add_snippet("claim_notification_requirements", lambda c: has(c.normalized_text, "notify", "notification", "intimate the claim", "inform the insurer"))
    add_snippet("required_documents", lambda c: has(c.normalized_text, "documents required", "required documents", "submit the following documents"))
    add_snippet("cashless_conditions", lambda c: has(c.normalized_text, "cashless"))
    add_snippet("reimbursement_conditions", lambda c: has(c.normalized_text, "reimbursement", "reimburse"))
    add_snippet("claim_submission_deadline", lambda c: has(c.normalized_text, "claim") and has(c.normalized_text, "within", "deadline", "days of discharge", "days of"))
    add_snippet("grievance_contact", lambda c: has(c.normalized_text, "grievance", "ombudsman", "complaint against"))

    drafts: list[FieldDraft] = []
    for name in CORE_FIELDS:
        if name == "exclusions":
            continue  # multi-row, appended below
        drafts.append(found.get(name) or FieldDraft(
            field_name=name, value=None, validation_status="not_found"
        ))

    # Exclusions: one row per exclusion clause; absence stays explicit.
    exclusion_clauses = [c for c in clauses if c.category == "exclusion"]
    if exclusion_clauses:
        for idx, clause in enumerate(clauses):
            if clause.category != "exclusion":
                continue
            drafts.append(FieldDraft(
                field_name="exclusions",
                value=_snippet(clause.normalized_text, 300),
                original_text=_snippet(clause.normalized_text),
                page_number=clause.page_number,
                clause_index=idx,
            ))
    else:
        drafts.append(FieldDraft(field_name="exclusions", value=None, validation_status="not_found"))
    return drafts
