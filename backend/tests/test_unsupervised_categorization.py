"""Tests for the Unsupervised ML PDF Recognition & Categorization System."""

from ml.unsupervised.categories import UNKNOWN_CATEGORY
from ml.unsupervised.engine import UnsupervisedCategorizer


def test_single_document_categories():
    engine = UnsupervisedCategorizer(prefer_sentence_transformers=False)

    samples = [
        (
            "health_policy.pdf",
            "This health insurance mediclaim policy covers hospitalization, ICU room rent, "
            "cashless network hospital admission, pre existing disease waiting period, and copayment.",
            "Health Insurance",
        ),
        (
            "motor_policy.pdf",
            "Comprehensive motor insurance policy for private car vehicle. Insured declared value IDV, "
            "zero depreciation cover, third party liability, registration number, chassis number, NCB.",
            "Motor Insurance",
        ),
        (
            "travel_policy.pdf",
            "Overseas international travel insurance certificate covering trip cancellation, flight delay, "
            "baggage loss, passport loss, schengen visa, and emergency medical evacuation.",
            "Travel Insurance",
        ),
        (
            "home_policy.pdf",
            "Householder home insurance policy covering building structure and contents against fire, "
            "lightning, earthquake, flood, storm, burglary, and theft.",
            "Home Insurance",
        ),
        (
            "term_life.pdf",
            "Pure term insurance protection plan with level term death benefit, sum assured paid to nominee, "
            "waiver of premium rider, and smoking status underwriting.",
            "Term Insurance",
        ),
        (
            "personal_accident.pdf",
            "Personal accident insurance policy covering accidental death, permanent total disability, "
            "permanent partial disability, temporary total disability weekly benefit, and ambulance charges.",
            "Personal Accident Insurance",
        ),
    ]

    for filename, text, expected_category in samples:
        result = engine.categorize_single(text, filename=filename)
        assert result.insurance_category == expected_category, (
            f"Expected {expected_category} for {filename}, got {result.insurance_category} "
            f"(scores={result.category_scores})"
        )
        assert 0.0 <= result.confidence <= 1.0
        assert len(result.top_keywords) > 0


def test_unknown_and_empty_documents_not_forced():
    engine = UnsupervisedCategorizer(prefer_sentence_transformers=False)

    empty_res = engine.categorize_single("", filename="blank.pdf")
    assert empty_res.insurance_category == UNKNOWN_CATEGORY
    assert empty_res.review_required is True
    assert empty_res.confidence_level == "uncertain"

    unrelated_res = engine.categorize_single(
        "Chocolate cake recipe: mix flour, sugar, cocoa powder, eggs, butter, and bake at 180 degrees.",
        filename="recipe.pdf",
    )
    assert unrelated_res.insurance_category == UNKNOWN_CATEGORY
    assert unrelated_res.review_required is True


def test_document_type_detection():
    engine = UnsupervisedCategorizer(prefer_sentence_transformers=False)

    claim_res = engine.categorize_single(
        "Claim form for hospital bill reimbursement and cashless claim intimation. "
        "Attach discharge summary, surveyor report, claim number, and cancelled cheque.",
        filename="claim_form.pdf",
    )
    assert claim_res.document_type == "claim_document"

    premium_res = engine.categorize_single(
        "Premium receipt and tax certificate under section 80D. Total premium paid including "
        "GST, CGST, SGST, transaction id, payment confirmation, and renewal notice.",
        filename="premium_receipt.pdf",
    )
    assert premium_res.document_type == "premium_document"


def test_multilingual_indian_language_support():
    engine = UnsupervisedCategorizer(prefer_sentence_transformers=False)

    hindi_health = (
        "स्वास्थ्य बीमा पॉलिसी। अस्पताल भर्ती और कैशलेस इलाज की सुविधा। "
        "प्रतीक्षा अवधि और बीमित राशि शामिल है।"
    )
    res_hi = engine.categorize_single(hindi_health, filename="hindi_health.pdf")
    assert res_hi.insurance_category == "Health Insurance"

    telugu_motor = (
        "మోటార్ బీమా వాహన బీమా పాలసీ. కార్ బీమా మరియు ప్రమాద నష్టం కవరేజ్."
    )
    res_te = engine.categorize_single(telugu_motor, filename="telugu_motor.pdf")
    assert res_te.insurance_category == "Motor Insurance"


def test_batch_hdbscan_clustering():
    engine = UnsupervisedCategorizer(prefer_sentence_transformers=False)

    docs = [
        "Health insurance mediclaim hospitalization ICU room rent cashless network hospital",
        "Health insurance family floater inpatient outpatient pre existing disease waiting period",
        "Motor insurance car vehicle third party own damage IDV zero depreciation NCB",
        "Motor insurance bike two wheeler chassis number registration number cashless garage",
        "Travel insurance overseas flight delay baggage loss passport loss trip cancellation",
    ]
    results, summaries, cluster_out = engine.cluster_and_categorize(docs, min_cluster_size=2)
    assert len(results) == len(docs)
    assert cluster_out.method.startswith(("hdbscan", "sklearn_hdbscan"))
    # Verify health docs and motor docs get their respective labels.
    assert results[0].insurance_category == "Health Insurance"
    assert results[1].insurance_category == "Health Insurance"
    assert results[2].insurance_category == "Motor Insurance"
    assert results[3].insurance_category == "Motor Insurance"
    assert results[4].insurance_category == "Travel Insurance"
    assert all(isinstance(s.top_keywords, list) for s in summaries)
