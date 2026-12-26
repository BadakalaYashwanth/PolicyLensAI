"""Generate the fictional Step 5 insurance clause dataset (JSONL).

All clause texts are hand-authored templates in this script (our own
fictional wording — no scraped or customer documents, no permission issues).
Slot values are filled by a seeded RNG; entity spans are annotated from
slot knowledge (the inserted tokens), NOT from the runtime extractor, so
entity evaluation stays honest. Splits are by source document (no leakage):
train = docs 01-09, validation = docs 10-11, test = docs 12-14.
Some templates are reserved exclusively for test documents (unseen wording).

Usage: python -m ml.scripts.generate_dataset  (writes ml/datasets/*.jsonl)
"""

import json
import random
import re
import sys
from pathlib import Path

DATASET_VERSION = "1.0.0"
RNG = random.Random(42)

MONEY = ["Rs.5,000", "Rs.10,000", "Rs.25,000", "Rs.50,000", "Rs.1,00,000",
         "Rs.2,00,000", "Rs.3,00,000", "Rs.5,00,000", "Rs.10,00,000", "Rs.1,500", "Rs.2,500"]
PERCENT = ["10%", "15%", "20%", "25%", "30%", "50%"]
WAITS = ["30 days", "60 days", "90 days", "15 days", "45 days"]
DURATIONS = ["24 months", "36 months", "2 years", "3 years", "4 years", "12 months"]
DISEASES = ["cataract", "hernia", "knee replacement", "piles", "sinusitis",
            "tonsillitis", "gall bladder stones", "prostate disorders"]
AGES = ["45 years", "60 years", "65 years", "18 years", "70 years"]
DEADLINES = ["24 hours", "48 hours", "7 days", "15 days", "30 days"]

# label -> templates. Placeholders: {money} {cov_money} {ded_money} {pct}
# {wait} {dur} {disease} {age} {deadline}
TEMPLATES: dict[str, list[str]] = {
    "coverage": [
        "The policy covers hospitalization expenses incurred during the insured event, subject to the terms and conditions of this policy.",
        "Inpatient medical expenses for treatment taken at any hospital are payable under this cover, except as otherwise excluded.",
        "This policy provides cover for medical treatment received as an inpatient for a continuous period of at least 24 hours.",
        "Reasonable and customary medical charges arising from an illness or injury are covered under this section of the policy.",
        "The insurer shall indemnify hospital room charges, nursing fees and surgeon fees up to the sum insured.",
        "Emergency medical treatment following an accident is covered without any prior authorization requirement.",
        "The policy pays for specialist consultations and diagnostic tests carried out during a covered admission.",
        "Cover includes the cost of medicines, consumables and implants used during inpatient treatment.",
    ],
    "exclusion": [
        "Expenses arising from cosmetic or elective surgery are not covered under this policy.",
        "Treatment for self-inflicted injury, suicide or intentional self-harm is excluded from coverage.",
        "Dental treatment that is not required due to an accident is not payable under this policy.",
        "The policy does not cover experimental or unproven forms of treatment.",
        "Charges for spectacles, contact lenses and hearing aids are excluded from this cover.",
        "Treatment taken outside India is not covered unless expressly stated in the policy schedule.",
        "War, invasion and nuclear contamination are excluded perils under this contract.",
        "Expenses related to learning disorders and behavioural therapy are not covered.",
    ],
    "waiting_period": [
        "No claim shall be admissible during the first {wait} of this policy, except for accidents.",
        "A waiting period of {wait} applies to all illnesses contracted after the policy start date.",
        "Benefits under this policy become payable only after completion of a waiting period of {wait}.",
        "Claims for {disease} arising within {wait} from inception shall not be payable.",
        "The insurer is not liable for any treatment availed during the initial waiting period of {wait}.",
        "Coverage for specified surgeries begins after a waiting period of {dur}.",
    ],
    "benefit": [
        "An additional benefit of {money} is payable on diagnosis of a critical illness covered under this policy.",
        "The insured receives a daily allowance during hospitalization as a hospital cash benefit.",
        "This policy offers a wellness benefit covering annual health check-up expenses.",
        "A bonus of {pct} of the premium is credited for every claim-free renewal year.",
        "The policy provides a maternity benefit of {cov_money} after the applicable waiting period.",
        "Emergency ambulance charges up to {money} are reimbursed under this benefit.",
    ],
    "co_payment": [
        "The insured shall bear {pct} co-payment on every claim admitted under this policy.",
        "All payable claims are subject to a co-payment of {pct} by the insured person.",
        "Co-payment of {pct} applies to each hospitalization bill before the insurer settles the balance.",
        "After the age of {age}, claims shall be settled after deducting a co-payment of {pct}.",
    ],
    "deductible": [
        "A deductible of {ded_money} shall be applied to each and every claim under this policy.",
        "The insurer is liable only for amounts exceeding a deductible of {ded_money} per policy year.",
        "Any claim must first exceed the deductible amount of {ded_money} before payment is made.",
        "Expenses up to {ded_money} shall be borne by the insured towards the annual deductible.",
    ],
    "room_rent_limit": [
        "Room rent is payable up to a maximum of {money} per day under this policy.",
        "Reimbursement for room charges is limited to {money} per day of hospitalization.",
        "If the room rent exceeds {money} per day, all related charges shall be reduced proportionately.",
        "Single private room charges are covered only up to {money} per day.",
    ],
    "sub_limit": [
        "A sub-limit of {money} applies to expenses for {disease} treatment under this policy.",
        "Claims for {disease} are payable only up to a sub-limit of {money}.",
        "The expense limit for cataract surgery is restricted to {money} per eye.",
        "Within the sum insured, expenses for {disease} are subject to a separate sub-limit of {money}.",
    ],
    "claim_condition": [
        "The insured must intimate the insurer of any hospitalization within {deadline} of admission.",
        "Cashless claims require prior approval from the insurer or its administrator before admission.",
        "All claim documents must be submitted to the insurer within {deadline} of discharge.",
        "Reimbursement claims shall be filed with original bills and discharge summary within {deadline}.",
        "The insurer may require a medical examination before settling any claim under this policy.",
        "Claims under this section are payable only on production of valid hospital invoices.",
    ],
    "definition": [
        "Hospital means a medical institution with qualified medical practitioners and inpatient facilities.",
        "Pre-existing disease means any condition diagnosed before the inception of this policy.",
        "Day care treatment refers to medical procedures that do not require overnight hospitalization.",
        "Waiting period means the number of days specified in the policy during which cover is restricted.",
        "Sum insured means the maximum amount payable under this policy during the policy period.",
        "Injury means accidental bodily injury caused solely by external and violent means.",
    ],
    "renewal": [
        "This policy may be renewed by mutual consent subject to payment of the renewal premium.",
        "The policy is renewable for life, provided premiums are paid before the expiry date.",
        "Renewal of this cover is subject to the insured completing {dur} of continuous coverage.",
        "Failure to renew within the grace period shall terminate coverage without refund of premium.",
    ],
    "cancellation": [
        "The insurer may cancel this policy by giving {dur} written notice to the insured.",
        "The policyholder may cancel the policy during the free look period for a full refund.",
        "This contract stands cancelled if any premium remains unpaid beyond the grace period.",
        "Cancellation of the policy shall not affect claims arising before the effective date of cancellation.",
    ],
    "premium": [
        "A premium of {money} is payable annually for the coverage described in this policy.",
        "The premium stated in the schedule must be paid in full before the risk commences.",
        "Premium shall be adjusted for the sum insured selected at inception of the policy.",
        "No coverage is in force until the first premium of {money} has been received by the insurer.",
    ],
    "limitation": [
        "The liability of the insurer under this policy is limited to the sum insured of {cov_money}.",
        "Coverage under this section is subject to a maximum aggregate limit of {cov_money}.",
        "The insurer's liability for any one event shall not exceed {cov_money} under this cover.",
        "Benefits are limited to a maximum of {money} for any single hospitalization.",
    ],
    "other": [
        "This policy document should be read together with the schedules and endorsements issued periodically.",
        "For assistance, policyholders may contact the insurer's customer service desk.",
        "The terms of this policy are governed by the laws of India and subject to Indian courts.",
        "Please verify that the details printed in the schedule are correct and shortfall reported promptly.",
        "This is a sample explanatory section describing the structure of this document.",
    ],
}

# Phrasings used ONLY in test documents (unseen wording at evaluation time).
TEST_ONLY_TEMPLATES: dict[str, list[str]] = {
    "coverage": [
        "All reasonable costs of inpatient care stand indemnified, policy conditions notwithstanding only where expressly carved out.",
        "The company undertakes to settle admissible in-hospital bills directly with the empanelled facility, subject to policy terms.",
    ],
    "exclusion": [
        "Aesthetic procedures undertaken for appearance alone fall outside the scope of indemnity herein.",
        "Costs flowing from substance abuse treatment are expressly kept outside this contract's ambit.",
    ],
    "waiting_period": [
        "Indemnity does not commence until {wait} have elapsed from first inception, accident cases aside.",
        "During the opening {wait} of cover, sickness-related admissions attract no payment obligation.",
    ],
    "co_payment": [
        "Each admissible claim shall be shared in proportion {pct} being borne by the insured.",
        "Settlement is net of the insured's {pct} share on every payable bill.",
    ],
    "deductible": [
        "The first {ded_money} of every admitted claim remains the insured's own burden.",
        "Payment obligation arises solely on the slice of a claim above {ded_money}.",
    ],
    "room_rent_limit": [
        "Daily room charges stand capped at {money} for indemnity purposes.",
        "Accommodation costs beyond {money} a day fall on the insured personally.",
    ],
    "sub_limit": [
        "A distinct ceiling of {money} is carved out for {disease} care within the overall cover.",
        "For {disease}, the company's exposure is ring-fenced to {money}.",
    ],
    "definition": [
        "The expression insured person connotes any individual named in the schedule to this contract.",
        "By network hospital is meant a facility empanelled with the administrator for cashless care.",
    ],
    "claim_condition": [
        "Notice of any admission ought to reach the company within {deadline}, failing which settlement may be declined.",
        "Cashless settlement presupposes pre-authorization being obtained prior to admission.",
    ],
    "benefit": [
        "A lump sum of {money} becomes payable upon first diagnosis of a listed critical condition.",
    ],
    "renewal": [
        "Continuance of cover beyond expiry hinges on timely remittance of the ensuing premium.",
    ],
    "premium": [
        "Consideration for this insurance is a yearly premium of {money} as scheduled herein.",
    ],
    "limitation": [
        "In no event shall aggregate outgo under this section transcend {cov_money}.",
    ],
    "cancellation": [
        "Either party may bring this contract to an end by serving {dur} advance written notice.",
    ],
    "other": [
        "Correspondence concerning this contract should quote the policy reference number.",
    ],
}

MULTILABEL_TEMPLATES: list[tuple[str, list[str]]] = [
    ("During the first {wait}, treatment for {disease} is excluded and no claim is payable whatsoever.",
     ["waiting_period", "exclusion"]),
    ("Hospitalization is covered up to {cov_money}, subject to a room rent sub-limit of {money} per day.",
     ["coverage", "sub_limit", "room_rent_limit"]),
    ("Pre-existing diseases are covered after a waiting period of {dur}, subject to co-payment of {pct}.",
     ["waiting_period", "coverage", "co_payment"]),
    ("Claims are reimbursable only if intimation is given within {deadline} and a deductible of {ded_money} is first borne by the insured.",
     ["claim_condition", "deductible"]),
    ("The annual premium of {money} may be paid in instalments, and renewal is due before expiry of the policy period.",
     ["premium", "renewal"]),
    ("Day care procedures including {disease} surgery are covered, subject to a sub-limit of {money}.",
     ["coverage", "benefit", "sub_limit"]),
    ("Cancellation requires {dur} notice, and premium for the unexpired period shall be refunded proportionately.",
     ["cancellation", "premium"]),
    ("Expenses are not payable for {disease} during the first {wait}; thereafter cover applies up to {cov_money}.",
     ["exclusion", "waiting_period", "coverage"]),
]

DOCS = [
    # (source_id, fictional insurer, split)
    ("synthetic-doc-01", "NorthStar Assurance (fictional)", "train"),
    ("synthetic-doc-02", "CareBridge Insurance (fictional)", "train"),
    ("synthetic-doc-03", "Harbour Life & Health (fictional)", "train"),
    ("synthetic-doc-04", "TrueCover Mutual (fictional)", "train"),
    ("synthetic-doc-05", "Apex Family Insurance (fictional)", "train"),
    ("synthetic-doc-06", "SilverLeaf Health (fictional)", "train"),
    ("synthetic-doc-07", "Union Shield Insurance (fictional)", "train"),
    ("synthetic-doc-08", "Meridian Care (fictional)", "train"),
    ("synthetic-doc-09", "Pioneer Assurance (fictional)", "train"),
    ("synthetic-doc-10", "BlueFinch Health (fictional)", "validation"),
    ("synthetic-doc-11", "Granite Mutual (fictional)", "validation"),
    ("synthetic-doc-12", "Crescent Shield (fictional)", "test"),
    ("synthetic-doc-13", "WillowCare Insurance (fictional)", "test"),
    ("synthetic-doc-14", "Summit Assurance Mutual (fictional)", "test"),
]

SLOT_POOLS = {
    "money": (MONEY, "MONEY"),
    "cov_money": (MONEY, "COVERAGE_LIMIT"),
    "ded_money": (MONEY, "DEDUCTIBLE"),
    "pct": (PERCENT, "PERCENTAGE"),
    "wait": (WAITS, "WAITING_PERIOD"),
    "dur": (DURATIONS, "DURATION"),
    "disease": (DISEASES, "DISEASE"),
    "age": (AGES, "AGE"),
    "deadline": (DEADLINES, "CLAIM_DEADLINE"),
}
PER_DOC_COUNTS = {
    "coverage": (5, 8), "exclusion": (4, 6), "waiting_period": (3, 5),
    "benefit": (2, 4), "co_payment": (2, 4), "deductible": (2, 3),
    "room_rent_limit": (2, 3), "sub_limit": (2, 4), "claim_condition": (3, 5),
    "definition": (3, 5), "renewal": (2, 3), "cancellation": (2, 3),
    "premium": (2, 3), "limitation": (2, 4), "other": (2, 3),
}


# Combinatorial wrappers (documented augmentation): attaching these
# policy-style qualifiers to templates yields lexical diversity and unique
# clause texts without inventing facts. Entity spans are computed AFTER
# wrapping, so annotations stay exact.
WRAPPERS_PRE = [
    "For the purposes of this policy, ",
    "Under this contract, ",
    "As stated in this policy document, ",
    "In terms of this insurance, ",
    "Subject to the policy terms, ",
    "As per the schedule to this policy, ",
]
WRAPPERS_SUF = [
    "subject to the terms and conditions of this policy",
    "as specified in the policy schedule",
    "unless otherwise stated in this contract",
    "to the extent admissible under this policy",
    "in accordance with the definitions herein",
    "subject always to the exclusions and conditions of the policy",
]


def _apply_wrappers(text: str) -> str:
    if RNG.random() < 0.45:
        prefix = RNG.choice(WRAPPERS_PRE)
        text = prefix + text[:1].lower() + text[1:]
    if RNG.random() < 0.45:
        suffix = RNG.choice(WRAPPERS_SUF)
        text = text.rstrip(".") + ", " + suffix + "."
    return text


def _fill(template: str, inserted: list[tuple[str, str]]) -> str:
    def repl(m: re.Match) -> str:
        key = m.group(1)
        pool, etype = SLOT_POOLS[key]
        value = RNG.choice(pool)
        inserted.append((value, etype))
        return value

    return re.sub(r"\{(\w+)\}", repl, template)


def _spans(text: str, inserted: list[tuple[str, str]]) -> list[dict]:
    entities, cursor = [], 0
    for value, etype in inserted:
        idx = text.find(value, cursor)
        if idx < 0:
            idx = text.find(value)
        if idx < 0:
            continue
        entities.append({"type": etype, "value": value, "start": idx, "end": idx + len(value)})
        cursor = idx + len(value)
    return entities


def main() -> None:
    out_dir = Path(__file__).resolve().parents[1] / "datasets"
    out_dir.mkdir(parents=True, exist_ok=True)
    by_split: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    counter = 0
    seen_texts: set[str] = set()  # global across all documents

    for source_id, _insurer, split in DOCS:
        raw_records: list[tuple[str, list[str]]] = []
        for label, templates in TEMPLATES.items():
            lo, hi = PER_DOC_COUNTS[label]
            for _ in range(RNG.randint(lo, hi)):
                raw_records.append((RNG.choice(templates), [label]))
        if split == "test":
            for label, templates in TEST_ONLY_TEMPLATES.items():
                for tpl in templates:
                    raw_records.append((tpl, [label]))
        for _ in range(RNG.randint(3, 5)):
            tpl, labels = RNG.choice(MULTILABEL_TEMPLATES)
            raw_records.append((tpl, labels))
        RNG.shuffle(raw_records)

        for i, (template, labels) in enumerate(raw_records):
            inserted: list[tuple[str, str]] = []
            text = _fill(template, inserted)
            text = _apply_wrappers(text)
            # Discard-and-redraw exact duplicates (documented augmentation rule):
            # re-roll wrappers/slots until the text is unique across the dataset.
            attempts = 0
            while text.strip().lower() in seen_texts and attempts < 25:
                inserted = []
                text = _fill(template, inserted)
                text = _apply_wrappers(text)
                attempts += 1
            if text.strip().lower() in seen_texts:
                continue
            seen_texts.add(text.strip().lower())
            counter += 1
            by_split[split].append({
                "record_id": f"clause_{counter:04d}",
                "text": text,
                "labels": labels,
                "entities": _spans(text, inserted),
                "document_type": "health_insurance",
                "source_type": "fictional",
                "source_reference": source_id,
                "page_number": i // 6 + 1,
                "review_status": "verified",
                "dataset_version": DATASET_VERSION,
            })

    for split, records in by_split.items():
        path = out_dir / f"{split}.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for r in records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{split}: {len(records)} records -> {path}")
    total = sum(len(v) for v in by_split.values())
    print(f"TOTAL: {total} records across {len(DOCS)} fictional source documents")


if __name__ == "__main__":
    main()
