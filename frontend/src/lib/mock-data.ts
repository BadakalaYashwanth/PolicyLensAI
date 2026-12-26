import type {
  AnalysisResult,
  AnalysisHistoryRecord,
  DocumentSummary,
} from "./types";

/**
 * DEVELOPMENT MOCK DATA — entirely fictional.
 * Used only until the Step 3 backend exists. Every screen that renders this
 * data must label it as sample data. Never mix with production responses.
 */

export const SAMPLE_DOCUMENT_NAME = "sample-health-policy.pdf";

export const mockAnalysis: AnalysisResult = {
  id: "sample-policy",
  documentName: SAMPLE_DOCUMENT_NAME,
  isSampleData: true,
  overview: {
    insurer: "SampleCare Insurance (fictional)",
    policyName: "Sample Health Secure Plan",
    policyType: "Health insurance",
    sumInsured: "₹5,00,000 per policy year (fictional sample value)",
    premium: null,
    policyPeriod: "1 policy year (fictional sample value)",
    waitingPeriods: "30 days for most illnesses; 2 years for listed surgeries (fictional sample values)",
    copayment: "10% co-payment on claims above ₹1,00,000 (fictional sample value)",
    importantConditions:
      "Cashless treatment at network hospitals after initial waiting period (fictional sample value).",
  },
  pros: [
    {
      id: "pro-1",
      kind: "pro",
      title: "Cashless hospitalisation at network hospitals",
      explanation:
        "The sample policy states that treatment at listed network hospitals can be settled cashlessly, so the hospital bills the insurer directly.",
      importance:
        "You avoid paying the full hospital bill upfront and claiming reimbursement later.",
      evidence: {
        pageNumber: 4,
        clauseReference: "Clause 3.2 — Cashless facility",
        supportingExcerpt:
          "Insured persons may avail cashless treatment at any Network Hospital after completion of the initial waiting period.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "explicitly-stated",
      },
    },
    {
      id: "pro-2",
      kind: "pro",
      title: "Pre- and post-hospitalisation expenses covered",
      explanation:
        "Medical expenses for consultations and tests shortly before admission, and follow-up care after discharge, are included up to stated limits.",
      importance:
        "Costs around a hospital visit are often paid out of pocket; inclusion reduces surprise bills.",
      evidence: {
        pageNumber: 7,
        clauseReference: "Clause 5.1 — Pre and post hospitalisation",
        supportingExcerpt:
          "Reasonable medical expenses incurred 30 days prior to and 60 days after hospitalisation are payable subject to the sum insured.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "explicitly-stated",
      },
    },
    {
      id: "pro-3",
      kind: "pro",
      title: "Day-care procedures included",
      explanation:
        "Listed day-care surgeries that do not require a full overnight stay are covered.",
      importance:
        "Many modern treatments are day-care procedures; coverage means you do not pay fully yourself.",
      evidence: {
        pageNumber: 9,
        clauseReference: "Clause 5.4 — Day care procedures",
        supportingExcerpt:
          "Day care procedures listed in Annexure-A are covered when performed at a network hospital.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "explicitly-stated",
      },
    },
  ],
  cons: [
    {
      id: "con-1",
      kind: "con",
      title: "30-day initial waiting period",
      explanation:
        "Most illnesses are not covered during the first 30 days of the policy, except accidents.",
      importance:
        "If you fall ill shortly after buying the policy, hospital bills in that window are yours to pay.",
      evidence: {
        pageNumber: 3,
        clauseReference: "Clause 2.1 — Waiting period",
        supportingExcerpt:
          "No claim shall be payable for hospitalisation during the first 30 days, except arising from an accident.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "explicitly-stated",
      },
    },
    {
      id: "con-2",
      kind: "con",
      title: "Two-year wait for listed surgeries",
      explanation:
        "Surgeries such as knee replacement and hernia are covered only after two continuous policy years.",
      importance:
        "A planned surgery within the first two years would not be reimbursed.",
      evidence: {
        pageNumber: 3,
        clauseReference: "Clause 2.3 — Specific waiting periods",
        supportingExcerpt:
          "Knee replacement, hernia and cataract are covered after 24 months of continuous coverage.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "explicitly-stated",
      },
    },
    {
      id: "con-3",
      kind: "con",
      title: "Room-rent sub-limit may apply",
      explanation:
        "The sample wording limits room rent reimbursement; the exact limit could not be fully confirmed from the excerpt.",
      importance:
        "Choosing a more expensive room could reduce how much of the bill the insurer pays.",
      evidence: {
        pageNumber: 6,
        clauseReference: "Clause 4.2 — Room rent",
        supportingExcerpt:
          "Room rent is payable up to the limits specified in the policy schedule.",
        documentName: SAMPLE_DOCUMENT_NAME,
        status: "partially-supported",
      },
    },
  ],
  questions: [
    {
      id: "q-1",
      question: "What is the exact room-rent sub-limit in my policy schedule?",
      reason:
        "The policy wording refers to a schedule limit, so the exact amount is not clear from the main text.",
      relatedCondition: "Room-rent sub-limit (Clause 4.2)",
      pageNumber: 6,
    },
    {
      id: "q-2",
      question: "Does the 10% co-payment apply to every claim or only large claims?",
      reason:
        "Co-payment wording mentions a threshold; confirming its scope avoids unexpected out-of-pocket costs.",
      relatedCondition: "Co-payment condition",
      pageNumber: 5,
    },
    {
      id: "q-3",
      question: "Which surgeries have a two-year waiting period, and is the full list available?",
      reason:
        "Only examples appear in the excerpt; a complete list helps plan treatments.",
      relatedCondition: "Specific waiting periods (Clause 2.3)",
      pageNumber: 3,
    },
    {
      id: "q-4",
      question: "Is pre-existing disease coverage available as an add-on, and after how long?",
      reason: "The sample document does not state a pre-existing disease waiting period.",
      relatedCondition: "Not stated in the sample document",
      pageNumber: null,
    },
  ],
};

export const mockDocuments: DocumentSummary[] = [
  {
    id: "sample-policy",
    documentName: SAMPLE_DOCUMENT_NAME,
    insurer: "SampleCare Insurance (fictional)",
    uploadDate: "2026-12-20",
    status: "analyzed",
  },
];

export const mockHistory: AnalysisHistoryRecord[] = [
  {
    id: "sample-policy",
    documentName: SAMPLE_DOCUMENT_NAME,
    analysisDate: "2026-12-20",
    status: "analyzed",
    reportAvailable: false,
  },
];
