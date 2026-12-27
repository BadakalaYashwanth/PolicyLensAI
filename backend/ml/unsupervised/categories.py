"""Semantic category and document-type definitions for unsupervised matching.

No supervised training labels are used. Instead, document embeddings and cluster
characteristics are compared via cosine similarity against these natural-language
semantic descriptions (with multilingual Indian-language terms included).
"""

UNKNOWN_CATEGORY = "Unknown / Unclassified Documents"
OTHER_CATEGORY = "Other Insurance"

# 9 required insurance categories with rich semantic descriptions.
INSURANCE_CATEGORIES: dict[str, str] = {
    "Health Insurance": (
        "health insurance mediclaim hospitalization inpatient outpatient room rent "
        "icu cashless network hospital pre existing disease waiting period copayment "
        "deductible daycare procedures maternity critical illness sum insured no claim bonus "
        "restoration benefit tpa pre authorization discharge summary medical expenses "
        "स्वास्थ्य बीमा अस्पताल भर्ती कैशलेस వైద్య బీమా ఆరోగ్య బీమా ఆసుపత్రి"
    ),
    "Life Insurance": (
        "life insurance endowment whole life money back ulip unit linked insurance plan "
        "maturity benefit death benefit survival benefit reversionary bonus vested bonus "
        "surrender value paid up value policyholder life assured nominee premium paying term "
        "policy term rider accidental death critical illness annuity pension "
        "जीवन बीमा परिपक्वता लाभ मृत्यु लाभ జీవిత బీమా"
    ),
    "Term Insurance": (
        "term insurance pure term life protection plan level term increasing term "
        "return of premium death benefit nominee sum assured policy term limited pay "
        "regular pay single pay terminal illness waiver of premium accidental death rider "
        "smoking status underwriting medical examination claim settlement ratio "
        "टर्म बीमा टर्म प्लान शुद्ध सुरक्षा టర్మ్ బీమా"
    ),
    "Motor Insurance": (
        "motor insurance car insurance two wheeler bike commercial vehicle third party "
        "own damage comprehensive package policy idv insured declared value zero depreciation "
        "bumper to bumper engine protect ncb no claim bonus registration number chassis number "
        "engine number cubic capacity rto garage cashless repair road side assistance "
        "मोटर बीमा वाहन बीमा कार बीमा మోటార్ బీమా వాహన బీమా"
    ),
    "Travel Insurance": (
        "travel insurance overseas international domestic trip cancellation trip delay "
        "flight delay baggage loss passport loss missed connection emergency medical evacuation "
        "repatriation schengen visa multi trip single trip adventure sports coverage "
        "insured journey departure arrival destination "
        "यात्रा बीमा उड़ान देरी सामान खोना ప్రయాణ బీమా"
    ),
    "Home Insurance": (
        "home insurance house building structure contents fire lightning explosion storm "
        "flood earthquake riot strike burglary theft householder package policy reinstatement value "
        "market value carpet area built up area electrical breakdown appliance cover "
        "rent for alternative accommodation jewellery valuables "
        "गृह बीमा मकान बीमा आग चोरी గృహ బీమా"
    ),
    "Personal Accident Insurance": (
        "personal accident insurance accidental death permanent total disability "
        "permanent partial disability temporary total disability weekly benefit "
        "fracture cover ambulance charges education grant modification of residence "
        "capital sum insured violent external visible means "
        "व्यक्तिगत दुर्घटना बीमा विकलांगता ప్రమాద బీమా"
    ),
    "Other Insurance": (
        "general insurance commercial insurance liability insurance marine cargo "
        "cyber insurance pet insurance crop insurance fidelity guarantee workmen compensation "
        "fire insurance engineering insurance burglary insurance credit insurance "
        "business interruption directors and officers professional indemnity"
    ),
}

# All 9 canonical categories in display order.
ALL_CATEGORY_NAMES: list[str] = [
    "Health Insurance",
    "Life Insurance",
    "Term Insurance",
    "Motor Insurance",
    "Travel Insurance",
    "Home Insurance",
    "Personal Accident Insurance",
    "Other Insurance",
    UNKNOWN_CATEGORY,
]

# 6 document types with semantic descriptions.
DOCUMENT_TYPES: dict[str, str] = {
    "policy_document": (
        "policy document policy wordings full terms definitions coverage operative clause "
        "general exclusions standard provisions conditions endorsements governing law "
        "grievance redressal ombudsman free look period cancellation renewal"
    ),
    "policy_schedule": (
        "policy schedule certificate of insurance policy number insured name address "
        "sum insured premium amount policy start date expiry date period of insurance "
        "nominee details intermediary agent code place of issue authorized signatory"
    ),
    "insurance_brochure": (
        "insurance brochure sales literature product highlights key features why choose "
        "plan benefits at a glance eligibility entry age illustration sample premium "
        "disclaimer brochure marketing booklet"
    ),
    "terms_and_conditions": (
        "terms and conditions general conditions special conditions warranties exclusions "
        "waiting periods clauses definitions obligations dispute resolution arbitration "
        "statutory notices regulatory disclosures"
    ),
    "claim_document": (
        "claim form claim document reimbursement cashless claim intimation hospital bill "
        "discharge summary settlement letter surveyor report loss assessment claim number "
        "bank account details cancelled cheque supporting documents"
    ),
    "premium_document": (
        "premium receipt premium notice renewal notice tax certificate section 80d 80c "
        "payment confirmation invoice transaction id gst cgst sgst igst total premium paid "
        "installment due date payment mode"
    ),
}
