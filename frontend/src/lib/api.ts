import { config } from "./config";
import { mockAnalysis, mockDocuments, mockHistory } from "./mock-data";
import type {
  AnalysisResult,
  AnalysisHistoryRecord,
  AssistantConversationInfo,
  AuthResult,
  ChatMessageData,
  EvidenceRef,
  DocumentStatus,
  DocumentSummary,
  EvidenceStatus,
  ExtractedClauseInfo,
  ExtractedFieldInfo,
  ExtractedPageInfo,
  ExtractedSectionInfo,
  ExtractedTableInfo,
  Finding,
  HybridConflictInfo,
  HybridFindingInfo,
  HybridStatusInfo,
  HybridSummaryInfo,
  MlResultsInfo,
  ProcessingStatusDetailInfo,
  ProcessingStatusInfo,
  ProcessingStage,
} from "./types";

/**
 * PolicyLens AI frontend API service layer.
 *
 * Step 2 introduced the interface with a mock implementation. Step 3 wires
 * the HTTP implementation to the real FastAPI backend (`/api/v1`). The mock
 * remains the default only while NEXT_PUBLIC_API_BASE_URL is unset, and is
 * always labelled in the UI. Mock and production data are never mixed.
 *
 * Auth: when a token exists in localStorage it is sent as a Bearer token.
 * Ownership is enforced by the backend; the frontend never decides access.
 */

/** Step 10 generated-report summary (mirrors backend ReportPublic). */
export interface ReportSummary {
  id: string;
  documentId: string;
  analysisId: string | null;
  status: "pending" | "generating" | "ready" | "failed";
  reportType: "full" | "executive";
  version: number;
  language: string;
  translationStatus?: string;
  originalLanguage?: string;
  errorMessage: string | null;
  fileSizeBytes: number | null;
  downloadAvailable: boolean;
  isStale: boolean;
  createdAt: string;
  updatedAt: string;
}

/** Step 12 email delivery summary (mirrors backend EmailDeliveryPublic). */
export interface EmailDeliverySummary {
  id: string;
  reportId: string | null;
  recipientEmail: string;
  subject: string;
  message: string | null;
  provider: string;
  providerMessageId: string | null;
  status: string;
  failureReason: string | null;
  failureDetail: string | null;
  retryCount: number;
  createdAt: string | null;
  submittedAt: string | null;
  deliveredAt: string | null;
}

export interface EmailPreviewResult {
  deliveryId: string;
  confirmationToken: string;
  expiresAt: string;
  preview: {
    reportId: string;
    attachmentFilename: string;
    attachmentSizeBytes: number;
    recipientEmail: string;
    subject: string;
    message: string | null;
    language: string;
  };
}

/** Step 13 WhatsApp delivery summary (mirrors backend WhatsAppDeliveryPublic). */
export interface WhatsAppDeliverySummary {
  id: string;
  reportId: string | null;
  recipientPhone: string;
  message: string | null;
  provider: string;
  providerMessageId: string | null;
  providerMediaId: string | null;
  templateName: string | null;
  status: string;
  failureReason: string | null;
  failureDetail: string | null;
  retryCount: number;
  createdAt: string | null;
  submittedAt: string | null;
  deliveredAt: string | null;
  readAt: string | null;
}

export interface WhatsAppPreviewResult {
  deliveryId: string;
  confirmationToken: string;
  expiresAt: string;
  preview: {
    reportId: string;
    attachmentFilename: string;
    attachmentSizeBytes: number;
    recipientPhone: string;
    message: string | null;
    templateName: string | null;
    messagingNote: string;
    language: string;
  };
}

export interface PolicyLensApi {
  register(email: string, password: string): Promise<AuthResult>;
  login(email: string, password: string): Promise<AuthResult>;
  uploadDocument(file: File): Promise<{ documentId: string; isMock: boolean }>;
  getProcessingStatus(documentId: string): Promise<ProcessingStatusInfo>;
  getAnalysis(documentId: string, language?: string): Promise<AnalysisResult>;
  /** Step 14: saved language preference (real backend only). */
  getMe?(): Promise<{ preferredLanguage: string } | null>;
  updateLanguage?(language: string): Promise<void>;
  listRecentAnalyses(): Promise<DocumentSummary[]>;
  listPolicies(): Promise<DocumentSummary[]>;
  listHistory(): Promise<AnalysisHistoryRecord[]>;
  deleteDocument?(documentId: string): Promise<void>;
  // Step 8 policy assistant (persisted conversations, evidence-grounded)
  listAssistantConversations(documentId: string): Promise<AssistantConversationInfo[]>;
  createAssistantConversation(
    documentId: string,
    analysisId?: string | null,
    language?: string,
  ): Promise<AssistantConversationInfo>;
  getAssistantConversation(
    conversationId: string,
  ): Promise<{ conversation: AssistantConversationInfo; messages: ChatMessageData[] }>;
  sendAssistantMessage(
    conversationId: string,
    content: string,
    language?: string,
  ): Promise<{ userMessage: ChatMessageData; assistantMessage: ChatMessageData }>;
  deleteAssistantConversation(conversationId: string): Promise<void>;
  // Step 10 PDF reports (authenticated, owner-only; no public URLs)
  generateReport(
    documentId: string,
    reportType: "full" | "executive",
    analysisId?: string | null,
    language?: string,
  ): Promise<ReportSummary>;
  listReports(documentId: string): Promise<ReportSummary[]>;
  getReport(reportId: string): Promise<ReportSummary>;
  downloadReport(reportId: string): Promise<void>;
  deleteReport(reportId: string): Promise<void>;
  // Step 12 email delivery (preview → explicit confirm → send)
  previewEmail(input: {
    reportId: string;
    recipientEmail: string;
    subject?: string | null;
    message?: string | null;
    retryOfDeliveryId?: string | null;
    language?: string | null;
  }): Promise<EmailPreviewResult>;
  confirmEmail(confirmationToken: string): Promise<EmailDeliverySummary>;
  sendEmail(confirmationToken: string, idempotencyKey?: string): Promise<EmailDeliverySummary>;
  listEmailDeliveries(reportId?: string): Promise<EmailDeliverySummary[]>;
  // Step 13 WhatsApp delivery (preview → explicit confirm → send; Meta Cloud API)
  previewWhatsApp(input: {
    reportId: string;
    recipientPhone: string;
    message?: string | null;
    retryOfDeliveryId?: string | null;
    language?: string | null;
  }): Promise<WhatsAppPreviewResult>;
  confirmWhatsApp(confirmationToken: string): Promise<WhatsAppDeliverySummary>;
  sendWhatsApp(confirmationToken: string, idempotencyKey?: string): Promise<WhatsAppDeliverySummary>;
  listWhatsAppDeliveries(reportId?: string): Promise<WhatsAppDeliverySummary[]>;
  // Step 4 extraction review
  getExtractionPages(documentId: string): Promise<ExtractedPageInfo[]>;
  getExtractionSections(documentId: string): Promise<ExtractedSectionInfo[]>;
  getExtractionClauses(documentId: string): Promise<ExtractedClauseInfo[]>;
  getExtractedFields(documentId: string): Promise<ExtractedFieldInfo[]>;
  getExtractedTables(documentId: string): Promise<ExtractedTableInfo[]>;
  getProcessingStatusDetail(documentId: string): Promise<ProcessingStatusDetailInfo>;
  reprocessDocument(documentId: string): Promise<void>;
  // Step 5 ML predictions (never mixed with verified extraction facts)
  getMlResults(documentId: string): Promise<MlResultsInfo>;
  runMlAnalysis(documentId: string): Promise<void>;
  // Step 6 hybrid engine (technical inspection; not final Pros/Cons)
  getHybridStatus(analysisId: string): Promise<HybridStatusInfo>;
  getHybridSummary(analysisId: string): Promise<HybridSummaryInfo>;
  getHybridFindings(analysisId: string): Promise<HybridFindingInfo[]>;
  getHybridConflicts(analysisId: string): Promise<HybridConflictInfo[]>;
  runHybridAnalysis(documentId: string): Promise<void>;
  // Step 7 user feedback on a presentation finding
  submitFindingFeedback(
    analysisId: string,
    findingId: string,
    feedbackType: "helpful" | "unclear" | "evidence_mismatch" | "incorrect_explanation" | "missing_information",
    comment?: string,
  ): Promise<void>;
}

// --- Token storage -----------------------------------------------------------

const TOKEN_KEY = "policylens_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function storeToken(token: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(TOKEN_KEY, token);
  }
}

export function clearToken(): void {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

// --- Mock implementation (development only, clearly labelled) ----------------

const PROCESSING_FLOW: Array<{ stage: ProcessingStage; message: string; waitMs: number }> = [
  { stage: "uploading", message: "Uploading your document securely…", waitMs: 400 },
  { stage: "reading", message: "Reading your policy document…", waitMs: 450 },
  { stage: "extracting", message: "Extracting insurance information…", waitMs: 450 },
  { stage: "analysing", message: "Analysing benefits and limitations…", waitMs: 450 },
  { stage: "preparing", message: "Preparing your report…", waitMs: 400 },
];

class MockApiService implements PolicyLensApi {
  private statusIndex = -1;

  async register(email: string): Promise<AuthResult> {
    await delay(250);
    const result: AuthResult = {
      accessToken: "mock-token-development-only",
      user: { id: "mock-user", email },
    };
    storeToken(result.accessToken);
    return result;
  }

  async login(email: string): Promise<AuthResult> {
    return this.register(email);
  }

  async uploadDocument(file: File) {
    await delay(300);
    this.statusIndex = 0;
    return { documentId: mockAnalysis.id, isMock: true, fileName: file.name };
  }

  async getProcessingStatus(): Promise<ProcessingStatusInfo> {
    if (this.statusIndex < 0) {
      return { stage: "uploading", message: "Waiting to start…", isMock: true };
    }
    const current = PROCESSING_FLOW[this.statusIndex];
    await delay(current.waitMs);
    this.statusIndex += 1;
    if (this.statusIndex >= PROCESSING_FLOW.length) {
      return { stage: "completed", message: "Analysis complete.", isMock: true };
    }
    const next = PROCESSING_FLOW[this.statusIndex];
    return { stage: next.stage, message: next.message, isMock: true };
  }

  async getAnalysis(): Promise<AnalysisResult> {
    await delay(200);
    return mockAnalysis;
  }

  async listRecentAnalyses(): Promise<DocumentSummary[]> {
    await delay(150);
    return mockDocuments;
  }

  async listPolicies(): Promise<DocumentSummary[]> {
    await delay(150);
    return mockDocuments;
  }

  async listHistory(): Promise<AnalysisHistoryRecord[]> {
    await delay(150);
    return mockHistory;
  }

  async deleteDocument(): Promise<void> {
    await delay(150);
    // Mock only: no deletion happens on any server.
  }

  // Mock assistant (in-memory only; labelled sample data, never mixed with
  // real backend conversations).
  private mockConversation: AssistantConversationInfo | null = null;
  private mockMessages: ChatMessageData[] = [];

  async listAssistantConversations(documentId: string): Promise<AssistantConversationInfo[]> {
    await delay(150);
    return this.mockConversation && this.mockConversation.documentId === documentId
      ? [this.mockConversation]
      : [];
  }

  async createAssistantConversation(documentId: string): Promise<AssistantConversationInfo> {
    await delay(150);
    this.mockConversation = {
      id: `mock-conv-${Date.now()}`,
      documentId,
      analysisId: "mock-analysis-1",
      title: null,
      initialSuggestions: [
        "What are the waiting periods?",
        "Is there a deductible? If yes, how much?",
        "What are the major exclusions in this policy?",
      ],
    };
    this.mockMessages = [];
    return this.mockConversation;
  }

  async getAssistantConversation(): Promise<{
    conversation: AssistantConversationInfo;
    messages: ChatMessageData[];
  }> {
    await delay(150);
    if (!this.mockConversation) throw new Error("No mock conversation exists yet.");
    return { conversation: this.mockConversation, messages: [...this.mockMessages] };
  }

  async sendAssistantMessage(
    _conversationId: string,
    content: string,
  ): Promise<{ userMessage: ChatMessageData; assistantMessage: ChatMessageData }> {
    await delay(500);
    const userMessage: ChatMessageData = {
      id: `msg-user-${Date.now()}`,
      role: "user",
      content,
    };
    const q = content.toLowerCase();
    let assistantMessage: ChatMessageData;
    if (q.includes("cover") || q.includes("benefit")) {
      assistantMessage = {
        id: `msg-${Date.now()}`,
        role: "assistant",
        content:
          "Based on the sample document, this policy covers hospitalisation at network hospitals (cashless), pre- and post-hospitalisation expenses, and listed day-care procedures. This is sample data shown for development only.",
        sourcePage: 4,
        evidenceStatus: "explicitly_stated",
        explanation: "Sample explanation (development mode).",
        evidence: [
          { pageNumber: 4, excerpt: "Sample clause: hospitalisation at network hospitals is covered on cashless basis. (Sample data.)", clauseCategory: "coverage" },
        ],
        followUps: ["What are the major exclusions in this policy?"],
      };
    } else if (q.includes("exclusion") || q.includes("not cover")) {
      assistantMessage = {
        id: `msg-${Date.now()}`,
        role: "assistant",
        content:
          "Common limits in the sample document include a 30-day initial waiting period and a two-year wait for certain surgeries such as knee replacement. Individual treatment exclusions vary — please confirm with the insurer. (Sample data.)",
        sourcePage: 3,
        evidenceStatus: "explicitly_stated",
        evidence: [
          { pageNumber: 3, excerpt: "Sample clause: listed surgeries are covered only after 24 months. (Sample data.)", clauseCategory: "exclusion" },
        ],
      };
    } else if (q.includes("waiting")) {
      assistantMessage = {
        id: `msg-${Date.now()}`,
        role: "assistant",
        content:
          "The sample policy has a 30-day initial waiting period for most illnesses (accidents excepted), and 24 months for listed surgeries. (Sample data.)",
        sourcePage: 3,
        evidenceStatus: "explicitly_stated",
        evidence: [
          { pageNumber: 3, excerpt: "Sample clause: initial waiting period of 30 days. (Sample data.)", clauseCategory: "waiting_period" },
        ],
        followUps: ["Is there a deductible? If yes, how much?"],
      };
    } else if (q.includes("simple")) {
      assistantMessage = {
        id: `msg-${Date.now()}`,
        role: "assistant",
        content:
          "In simple terms: after the first 30 days, the policy pays for hospital bills at network hospitals, including many day-care procedures — but some surgeries only become covered after two years. (Sample data.)",
        sourcePage: 4,
        evidenceStatus: "explicitly_stated",
      };
    } else {
      assistantMessage = {
        id: `msg-${Date.now()}`,
        role: "assistant",
        content:
          "I could not find sufficient information in the uploaded policy document to confirm this. Please check with the insurance provider. (Development mock — no real document is connected in this build.)",
        sourcePage: null,
        evidenceStatus: "not_found",
      };
    }
    this.mockMessages.push(userMessage, assistantMessage);
    return { userMessage, assistantMessage };
  }

  async deleteAssistantConversation(): Promise<void> {
    await delay(150);
    this.mockConversation = null;
    this.mockMessages = [];
  }

  async generateReport(): Promise<ReportSummary> {
    throw new Error("PDF reports are not available in demo mode. Connect the backend to generate reports.");
  }

  async listReports(): Promise<ReportSummary[]> {
    return [];
  }

  async getReport(): Promise<ReportSummary> {
    throw new Error("PDF reports are not available in demo mode.");
  }

  async downloadReport(): Promise<void> {
    throw new Error("PDF reports are not available in demo mode.");
  }

  async deleteReport(): Promise<void> {
    throw new Error("PDF reports are not available in demo mode.");
  }

  async previewEmail(): Promise<EmailPreviewResult> {
    throw new Error("Email is not available in demo mode. Connect the backend to send reports by email.");
  }

  async confirmEmail(): Promise<EmailDeliverySummary> {
    throw new Error("Email is not available in demo mode.");
  }

  async sendEmail(): Promise<EmailDeliverySummary> {
    throw new Error("Email is not available in demo mode.");
  }

  async listEmailDeliveries(): Promise<EmailDeliverySummary[]> {
    return [];
  }

  async previewWhatsApp(): Promise<WhatsAppPreviewResult> {
    throw new Error("WhatsApp is not available in demo mode. Connect the backend to send reports via WhatsApp.");
  }

  async confirmWhatsApp(): Promise<WhatsAppDeliverySummary> {
    throw new Error("WhatsApp is not available in demo mode.");
  }

  async sendWhatsApp(): Promise<WhatsAppDeliverySummary> {
    throw new Error("WhatsApp is not available in demo mode.");
  }

  async listWhatsAppDeliveries(): Promise<WhatsAppDeliverySummary[]> {
    return [];
  }

  // Mock extraction (sample data — UI labels it as development mode).
  async getExtractionPages(): Promise<ExtractedPageInfo[]> {
    await delay(150);
    return [
      {
        id: "mock-page-1",
        pageNumber: 1,
        extractionMethod: "native_pdf",
        extractionStatus: "success",
        normalizedText:
          "POLICY SCHEDULE\n\nInsurance Company: SampleCare Insurance (fictional)\nPolicy Name: Sample Health Secure Plan\nSum Insured: Rs.5,00,000 (fictional sample value)",
        charCount: 120,
        ocrEngine: null,
        ocrLanguage: null,
        ocrConfidence: null,
        errorMessage: null,
      },
    ];
  }

  async getExtractionSections(): Promise<ExtractedSectionInfo[]> {
    await delay(100);
    return [
      { id: "mock-sec-1", title: "POLICY SCHEDULE", category: "policy_schedule", startPage: 1, endPage: 1 },
      { id: "mock-sec-2", title: "WAITING PERIODS", category: "waiting_periods", startPage: 3, endPage: 3 },
    ];
  }

  async getExtractionClauses(): Promise<ExtractedClauseInfo[]> {
    await delay(100);
    return mockAnalysis.pros.concat(mockAnalysis.cons).map((f) => ({
      id: f.id,
      clauseNumber: f.evidence.clauseReference,
      category: f.kind === "pro" ? "benefit" : "limitation",
      text: f.evidence.supportingExcerpt ?? f.explanation,
      pageNumber: f.evidence.pageNumber ?? 0,
    }));
  }

  async getExtractedFields(): Promise<ExtractedFieldInfo[]> {
    await delay(100);
    return [
      { id: "mock-field-1", fieldName: "insurer", value: "SampleCare Insurance (fictional)", originalText: "Insurance Company: SampleCare Insurance (fictional)", pageNumber: 1, validationStatus: "extracted" },
      { id: "mock-field-2", fieldName: "premium_amount", value: null, originalText: null, pageNumber: null, validationStatus: "not_found" },
    ];
  }

  async getExtractedTables(): Promise<ExtractedTableInfo[]> {
    await delay(100);
    return [];
  }

  async getProcessingStatusDetail(): Promise<ProcessingStatusDetailInfo> {
    await delay(100);
    return {
      documentStatus: "completed",
      extractionStatus: "completed",
      processingStage: "completed",
      errorMessage: null,
      logs: [
        { id: "mock-log-1", stage: "validating", status: "info", message: "Validating PDF structure.", pageNumber: null, createdAt: "2026-12-25T00:00:00Z" },
        { id: "mock-log-2", stage: "completed", status: "info", message: "Extraction complete.", pageNumber: null, createdAt: "2026-12-25T00:00:05Z" },
      ],
      analysisId: "mock-analysis-1",
      mlStatus: "completed",
      hybridStatus: "completed",
    };
  }

  async reprocessDocument(): Promise<void> {
    await delay(200);
    // Mock only: nothing is reprocessed on a server.
  }

  // Mock ML results (sample data only — the UI labels development mode;
  // never presented as real model output).
  async getMlResults(): Promise<MlResultsInfo> {
    await delay(150);
    return {
      documentId: "mock-document",
      mlStatus: "completed",
      modelAvailable: false,
      modelVersion: "mock",
      reviewThreshold: null,
      disclaimer:
        "MOCK development sample — these are illustrative predictions, not real model output and not verified facts.",
      clauses: [
        {
          clauseId: "mock-clause-1",
          clauseNumber: "4.2",
          pageNumber: 3,
          originalText:
            "A waiting period of 30 days applies from the policy commencement date, except for accidental injury. (fictional sample)",
          predictedLabels: [{ label: "waiting_period", probability: 0.97 }],
          topCandidate: { label: "waiting_period", probability: 0.97 },
          entities: [{ type: "WAITING_PERIOD", value: "30 days", start: 20, end: 27 }],
          isRestriction: true,
          matchedLabels: ["waiting_period"],
          criticalLabels: ["waiting_period"],
          reviewRequired: false,
          modelVersion: "mock",
        },
      ],
      totalClauses: 1,
      clausesWithPredictions: 1,
      clausesReviewRequired: 0,
      restrictionsFound: 1,
    };
  }

  async runMlAnalysis(): Promise<void> {
    await delay(200);
    // Mock only: no model runs.
  }

  // Mock hybrid results (sample data only — UI labels development mode).
  async getHybridStatus(): Promise<HybridStatusInfo> {
    await delay(120);
    return {
      hybridStatus: "completed", mlStatus: "completed", extractionStatus: "completed",
      findingsCount: 2, ruleExecutionsCount: 17, conflictsCount: 0,
      reviewRequiredCount: 1, unsupportedCount: 0,
    };
  }

  async getHybridSummary(): Promise<HybridSummaryInfo> {
    await delay(120);
    return {
      hybridStatus: "completed",
      overview: { insurer: "SampleCare Insurance (fictional)", policyName: null, policyType: null, sumInsured: "Rs.5,00,000", premium: null, policyPeriod: null },
      coverage: [{ category: "coverage", title: "Coverage stated in policy", extractedValue: null, pageNumber: 1, validationStatus: "verified_excerpt" }],
      restrictions: [{ category: "waiting_period", title: "Initial waiting period", extractedValue: "30 days", pageNumber: 1, validationStatus: "verified_excerpt" }],
      informationGaps: [{ category: "missing_information", title: "Premium not located", extractedValue: null, pageNumber: null, validationStatus: "requires_human_review" }],
      conflictsCount: 0, findingsCount: 2, reviewRequiredCount: 1,
      disclaimer: "MOCK development sample — illustrative findings, not real analysis.",
    };
  }

  async getHybridFindings(): Promise<HybridFindingInfo[]> {
    await delay(120);
    return [{
      id: "mock-finding-1", category: "waiting_period", title: "Initial waiting period",
      summary: "The policy states a waiting period of 30 days. (fictional sample)",
      detailedExplanation: "The policy states a waiting period of 30 days. (fictional sample)",
      explanationMethod: "template", extractedValue: "30 days",
      originalClauseText: "The initial waiting period is 30 days for all illnesses. (fictional sample)",
      supportingExcerpt: "The initial waiting period is 30 days for all illnesses. (fictional sample)",
      pageNumber: 1, clauseId: "mock-clause-1", ruleId: "WAITING_INITIAL_001",
      evidenceStatus: "explicitly_stated", validationStatus: "verified_excerpt",
      requiresReview: false, modelVersion: "mock",
    }];
  }

  async getHybridConflicts(): Promise<HybridConflictInfo[]> {
    await delay(120);
    return [];
  }

  async runHybridAnalysis(): Promise<void> {
    await delay(200);
    // Mock only: no analysis runs.
  }

  async submitFindingFeedback(): Promise<void> {
    await delay(150);
    // Mock only: feedback is not stored anywhere.
  }
}

// --- HTTP implementation (real FastAPI backend, Step 3) ----------------------

type BackendStatus = string;

function mapDocumentStatus(status: BackendStatus): DocumentStatus {
  switch (status) {
    case "completed":
      return "analyzed";
    case "queued":
    case "processing":
    case "review_required":
      return "processing";
    case "failed":
    case "cancelled":
      return "failed";
    default:
      return "uploaded";
  }
}

function mapProcessingStage(
  documentStatus: BackendStatus,
  jobStatus: string | null,
  processingStage?: string | null,
): ProcessingStage {
  // Step 4 granular pipeline stages take precedence while processing.
  switch (processingStage) {
    case "validating":
      return "reading";
    case "extracting_text":
    case "performing_ocr":
    case "cleaning_text":
      return "extracting";
    case "detecting_sections":
    case "segmenting_clauses":
      return "analysing";
    case "extracting_fields":
    case "saving_results":
      return "preparing";
    case "completed":
    case "review_required":
      return "completed";
    case "failed":
      return "failed";
    default:
      break;
  }
  const effective = jobStatus ?? documentStatus;
  switch (documentStatus) {
    case "uploaded":
      return "uploading";
    case "queued":
      return "reading";
    case "processing":
      return "analysing";
    case "completed":
    case "review_required":
      return "completed";
    case "failed":
      return "failed";
    default:
      return effective === "completed" ? "completed" : "uploading";
  }
}

const EVIDENCE_MAP: Record<string, EvidenceStatus> = {
  "explicitly-stated": "explicitly-stated",
  explicitly_stated: "explicitly-stated",
  derived: "derived",
  "partially-supported": "partially-supported",
  partially_supported: "partially-supported",
  "not-found": "not-found",
  not_found: "not-found",
  "requires-review": "requires-review",
  requires_review: "requires-review",
};

interface BackendFinding {
  id: string;
  kind: string;
  category: string | null;
  title: string;
  explanation: string;
  translated_title?: string | null;
  translated_explanation?: string | null;
  translation_status?: string | null;
  source_language?: string;
  importance: string | null;
  supporting_excerpt: string | null;
  page_number: number | null;
  clause_reference: string | null;
  confidence: number | null;
  evidence_status: string | null;
  extra?: {
    priority?: string;
    validation_status?: string;
    related_condition?: string | null;
  } | null;
}

function mapFinding(f: BackendFinding, documentName: string, analysisId?: string): Finding {
  const priority = f.extra?.priority;
  return {
    id: f.id,
    kind: f.kind === "con" ? "con" : "pro",
    title: f.title,
    explanation: f.explanation,
    importance: f.importance ?? "",
    evidence: {
      pageNumber: f.page_number,
      clauseReference: f.clause_reference,
      supportingExcerpt: f.supporting_excerpt,
      documentName,
      status: EVIDENCE_MAP[f.evidence_status ?? ""] ?? "requires-review",
    },
    confidenceScore: f.confidence ?? undefined,
    priority: priority === "high" || priority === "medium" || priority === "low" ? priority : undefined,
    validationStatus: f.extra?.validation_status,
    category: f.category ?? undefined,
    analysisId,
    translatedTitle: f.translated_title ?? null,
    translatedExplanation: f.translated_explanation ?? null,
    translationStatus: f.translation_status ?? null,
    sourceLanguage: f.source_language ?? "en",
  };
}

// --- Step 8 assistant DTOs (snake_case) --------------------------------------

interface BackendConversation {
  id: string;
  document_id: string;
  analysis_id: string;
  title: string | null;
  language?: string;
  created_at: string | null;
  updated_at: string | null;
  initial_suggestions: string[];
}

interface BackendEvidenceRef {
  clause_id: string | null;
  page_number: number | null;
  excerpt: string | null;
  section_name: string | null;
  clause_category: string | null;
  retrieval_score: number | null;
  embedding_model_version: string | null;
}

interface BackendAssistantMessage {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  intent: string | null;
  evidence_status: string | null;
  explanation: string | null;
  evidence: BackendEvidenceRef[];
  limitations: string[];
  follow_up_suggestions: string[];
  explanation_method: string | null;
  model_version: string | null;
  language?: string;
  translation_status?: string | null;
  created_at: string | null;
}

interface BackendConversationDetail {
  conversation: BackendConversation;
  messages: BackendAssistantMessage[];
}

interface BackendSendResponse {
  user_message: BackendAssistantMessage;
  assistant_message: BackendAssistantMessage;
}

function mapConversation(c: BackendConversation): AssistantConversationInfo {
  // language mapped below via return object
  return {
    id: c.id,
    documentId: c.document_id,
    analysisId: c.analysis_id,
    title: c.title,
    language: c.language ?? "en",
    initialSuggestions: c.initial_suggestions ?? [],
  };
}

function mapAssistantMessage(m: BackendAssistantMessage): ChatMessageData {
  const evidence: EvidenceRef[] = (m.evidence ?? []).map((e) => ({
    clauseId: e.clause_id,
    pageNumber: e.page_number,
    excerpt: e.excerpt,
    sectionName: e.section_name,
    clauseCategory: e.clause_category,
    retrievalScore: e.retrieval_score,
  }));
  return {
    id: m.id,
    role: m.role === "user" ? "user" : "assistant",
    content: m.content,
    sourcePage: evidence.find((e) => e.pageNumber != null)?.pageNumber ?? null,
    evidenceStatus: m.evidence_status,
    explanation: m.explanation,
    evidence,
    limitations: m.limitations ?? [],
    followUps: m.follow_up_suggestions ?? [],
    intent: m.intent,
    language: m.language ?? "en",
    translationStatus: m.translation_status ?? null,
  };
}

class HttpApiService implements PolicyLensApi {
  constructor(private baseUrl: string) {}

  private authHeaders(): Record<string, string> {
    const token = getStoredToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  private async errorMessage(res: Response): Promise<string> {
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") return body.detail;
      if (Array.isArray(body?.detail) && body.detail.length > 0) {
        return body.detail[0]?.msg ?? "The request could not be completed.";
      }
    } catch {
      /* non-JSON error body */
    }
    return `Request failed (${res.status}). Please try again.`;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...this.authHeaders(),
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      throw new Error(await this.errorMessage(res));
    }
    return res.json() as Promise<T>;
  }

  async register(email: string, password: string): Promise<AuthResult> {
    const data = await this.request<{
      access_token: string;
      user: { id: string; email: string };
    }>("/auth/register", { method: "POST", body: JSON.stringify({ email, password }) });
    storeToken(data.access_token);
    return { accessToken: data.access_token, user: data.user };
  }

  async login(email: string, password: string): Promise<AuthResult> {
    const data = await this.request<{
      access_token: string;
      user: { id: string; email: string };
    }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    storeToken(data.access_token);
    return { accessToken: data.access_token, user: data.user };
  }

  async uploadDocument(file: File) {
    const form = new FormData();
    form.append("file", file);
    const uploaded = await this.request<{ document_id: string }>("/documents/upload", {
      method: "POST",
      body: form,
    });
    // Kick off the backend analysis workflow immediately (Step 3 job queue).
    await this.request(`/documents/${uploaded.document_id}/analyse`, { method: "POST" });
    return { documentId: uploaded.document_id, isMock: false };
  }

  async getProcessingStatus(documentId: string): Promise<ProcessingStatusInfo> {
    const data = await this.request<{
      document_status: string;
      job_status: string | null;
      error_message: string | null;
      processing_stage?: string | null;
    }>(`/documents/${documentId}/status`);
    const stage = mapProcessingStage(data.document_status, data.job_status, data.processing_stage);
    const messages: Record<ProcessingStage, string> = {
      uploading: "Uploading document…",
      reading: "Document received — waiting to start processing…",
      extracting: "Reading policy document…",
      analysing: "Processing your document…",
      preparing: "Preparing your report…",
      completed: "Document processing workflow complete.",
      failed: data.error_message ?? "Processing failed. Please try again.",
    };
    return { stage, message: messages[stage], isMock: false };
  }

  async getMe(): Promise<{ preferredLanguage: string } | null> {
    try {
      const data = await this.request<{ preferred_language?: string }>("/auth/me");
      return { preferredLanguage: data.preferred_language ?? "en" };
    } catch {
      return null;
    }
  }

  async updateLanguage(language: string): Promise<void> {
    await this.request("/auth/me/language", {
      method: "PATCH",
      body: JSON.stringify({ language }),
    });
  }

  async getAnalysis(documentId: string, language?: string): Promise<AnalysisResult> {
    const query = language && language !== "en" ? `?language=${encodeURIComponent(language)}` : "";
    const data = await this.request<{
      document_id: string;
      analysis_id: string;
      status: string;
      pipeline_pending: boolean;
      language?: string;
      translation_status?: string;
      overview: Record<string, string | null>;
      pros: BackendFinding[];
      cons: BackendFinding[];
      questions: Array<{
        id: string;
        title?: string;
        explanation: string;
        translated_title?: string | null;
        translated_explanation?: string | null;
        translation_status?: string | null;
        importance: string | null;
        page_number: number | null;
        extra: {
          related_condition?: string | null;
          priority?: string;
          validation_status?: string;
        } | null;
      }>;
    }>(`/documents/${documentId}/analysis${query}`);
    const doc = await this.request<{ original_filename: string }>(
      `/documents/${documentId}`,
    ).catch(() => ({ original_filename: "uploaded document" }));
    return {
      id: data.document_id,
      analysisId: data.analysis_id,
      documentName: doc.original_filename,
      isSampleData: false,
      pipelinePending: data.pipeline_pending,
      language: data.language ?? "en",
      translationStatus: data.translation_status ?? "source",
      overview: {
        insurer: data.overview.insurer ?? null,
        policyName: data.overview.policy_name ?? null,
        policyType: data.overview.policy_type ?? null,
        sumInsured: data.overview.sum_insured ?? null,
        premium: data.overview.premium ?? null,
        policyPeriod: data.overview.policy_period ?? null,
        waitingPeriods: data.overview.waiting_periods ?? null,
        copayment: data.overview.copayment ?? null,
        importantConditions: data.overview.important_conditions ?? null,
      },
      pros: data.pros.map((f) => mapFinding(f, doc.original_filename, data.analysis_id)),
      cons: data.cons.map((f) => mapFinding(f, doc.original_filename, data.analysis_id)),
      questions: data.questions.map((q) => ({
        id: q.id,
        // Step 14: prefer the localized question; keep the original beside it.
        question: q.translated_explanation ?? q.translated_title ?? q.title ?? q.explanation,
        originalQuestion: q.title ?? q.explanation,
        translationStatus: q.translation_status ?? null,
        reason: q.importance ?? "",
        relatedCondition: q.extra?.related_condition ?? null,
        pageNumber: q.page_number,
        priority:
          q.extra?.priority === "high" || q.extra?.priority === "medium" || q.extra?.priority === "low"
            ? q.extra.priority
            : undefined,
        validationStatus: q.extra?.validation_status,
      })),
    };
  }

  private mapDocument(item: {
    id: string;
    original_filename: string;
    processing_status: string;
    uploaded_at: string;
  }): DocumentSummary {
    return {
      id: item.id,
      documentName: item.original_filename,
      insurer: null, // populated by the Step 4 extraction pipeline
      uploadDate: item.uploaded_at.slice(0, 10),
      status: mapDocumentStatus(item.processing_status),
    };
  }

  async listRecentAnalyses(): Promise<DocumentSummary[]> {
    const data = await this.request<{
      items: Array<Parameters<HttpApiService["mapDocument"]>[0]>;
    }>("/documents?page=1&page_size=5&sort=desc");
    return data.items.map((d) => this.mapDocument(d));
  }

  async listPolicies(): Promise<DocumentSummary[]> {
    const data = await this.request<{
      items: Array<Parameters<HttpApiService["mapDocument"]>[0]>;
    }>("/documents?page=1&page_size=100&sort=desc");
    return data.items.map((d) => this.mapDocument(d));
  }

  async listHistory(): Promise<AnalysisHistoryRecord[]> {
    const data = await this.request<
      Array<{
        document_id: string;
        document_name: string;
        analysis_date: string;
        status: string;
        report_available: boolean;
      }>
    >("/analyses");
    return data.map((r) => ({
      id: r.document_id,
      documentName: r.document_name,
      analysisDate: r.analysis_date.slice(0, 10),
      status: mapDocumentStatus(r.status),
      reportAvailable: r.report_available,
    }));
  }

  async deleteDocument(documentId: string): Promise<void> {
    // The Step 3 backend has no DELETE endpoint yet (documented limitation);
    // surface that honestly instead of pretending deletion happened.
    throw new Error(
      "Delete is not available on the server yet. It will be added with the authenticated document-management API.",
    );
  }

  // Step 8 assistant endpoints (snake_case DTOs mapped to camelCase).
  async listAssistantConversations(documentId: string): Promise<AssistantConversationInfo[]> {
    const data = await this.request<BackendConversation[]>(
      `/assistant/conversations?document_id=${encodeURIComponent(documentId)}`,
    );
    return data.map(mapConversation);
  }

  async createAssistantConversation(
    documentId: string,
    analysisId?: string | null,
    language?: string,
  ): Promise<AssistantConversationInfo> {
    const data = await this.request<BackendConversation>(`/assistant/conversations`, {
      method: "POST",
      body: JSON.stringify({
        document_id: documentId,
        analysis_id: analysisId ?? undefined,
        language: language ?? undefined,
      }),
    });
    return mapConversation(data);
  }

  async getAssistantConversation(conversationId: string): Promise<{
    conversation: AssistantConversationInfo;
    messages: ChatMessageData[];
  }> {
    const data = await this.request<BackendConversationDetail>(
      `/assistant/conversations/${conversationId}`,
    );
    return {
      conversation: mapConversation(data.conversation),
      messages: (data.messages ?? []).map(mapAssistantMessage),
    };
  }

  async sendAssistantMessage(
    conversationId: string,
    content: string,
    language?: string,
  ): Promise<{ userMessage: ChatMessageData; assistantMessage: ChatMessageData }> {
    const data = await this.request<BackendSendResponse>(
      `/assistant/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({ content, language: language ?? undefined }),
      },
    );
    return {
      userMessage: mapAssistantMessage(data.user_message),
      assistantMessage: mapAssistantMessage(data.assistant_message),
    };
  }

  async deleteAssistantConversation(conversationId: string): Promise<void> {
    await this.request<void>(`/assistant/conversations/${conversationId}`, { method: "DELETE" });
  }

  private mapReport(r: {
    id: string; document_id: string; analysis_id: string | null; status: ReportSummary["status"];
    report_type: string; version: number; language: string; translation_status?: string; original_language?: string; error_message: string | null;
    file_size_bytes: number | null; download_available: boolean; is_stale: boolean;
    created_at: string; updated_at: string;
  }): ReportSummary {
    return {
      id: r.id, documentId: r.document_id, analysisId: r.analysis_id, status: r.status,
      reportType: r.report_type === "executive" ? "executive" : "full", version: r.version,
      language: r.language, translationStatus: r.translation_status, originalLanguage: r.original_language,
      errorMessage: r.error_message, fileSizeBytes: r.file_size_bytes,
      downloadAvailable: r.download_available, isStale: r.is_stale,
      createdAt: r.created_at, updatedAt: r.updated_at,
    };
  }

  async generateReport(
    documentId: string,
    reportType: "full" | "executive",
    analysisId?: string | null,
    language?: string,
  ): Promise<ReportSummary> {
    const data = await this.request<{
      id: string; document_id: string; analysis_id: string | null; status: ReportSummary["status"];
      report_type: string; version: number; language: string; translation_status?: string; original_language?: string; error_message: string | null;
      file_size_bytes: number | null; download_available: boolean; is_stale: boolean;
      created_at: string; updated_at: string;
    }>("/reports/generate", {
      method: "POST",
      body: JSON.stringify({
        document_id: documentId,
        analysis_id: analysisId ?? null,
        report_type: reportType,
        format: "pdf",
        language: language ?? "en",
      }),
    });
    return this.mapReport(data);
  }

  async listReports(documentId: string): Promise<ReportSummary[]> {
    const data = await this.request<Array<{
      id: string; document_id: string; analysis_id: string | null; status: ReportSummary["status"];
      report_type: string; version: number; language: string; translation_status?: string; original_language?: string; error_message: string | null;
      file_size_bytes: number | null; download_available: boolean; is_stale: boolean;
      created_at: string; updated_at: string;
    }>>(`/reports?document_id=${encodeURIComponent(documentId)}`);
    return data.map((r) => this.mapReport(r));
  }

  async getReport(reportId: string): Promise<ReportSummary> {
    const data = await this.request<{
      id: string; document_id: string; analysis_id: string | null; status: ReportSummary["status"];
      report_type: string; version: number; language: string; translation_status?: string; original_language?: string; error_message: string | null;
      file_size_bytes: number | null; download_available: boolean; is_stale: boolean;
      created_at: string; updated_at: string;
    }>(`/reports/${reportId}`);
    return this.mapReport(data);
  }

  async downloadReport(reportId: string): Promise<void> {
    // Authenticated blob download — no public/permanent URL is ever used.
    const res = await fetch(`${this.baseUrl}/reports/${reportId}/download`, {
      headers: this.authHeaders(),
    });
    if (!res.ok) {
      throw new Error(await this.errorMessage(res));
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "policylens-policy-report.pdf";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async deleteReport(reportId: string): Promise<void> {
    // 204 responses have no JSON body, so don't route through request().
    const res = await fetch(`${this.baseUrl}/reports/${reportId}`, {
      method: "DELETE",
      headers: this.authHeaders(),
    });
    if (!res.ok) {
      throw new Error(await this.errorMessage(res));
    }
  }

  private mapDelivery(d: {
    id: string; report_id: string | null; recipient_email: string; subject: string;
    message: string | null; provider: string; provider_message_id: string | null;
    status: string; failure_reason: string | null; failure_detail: string | null;
    retry_count: number; created_at: string | null; submitted_at: string | null;
    delivered_at: string | null;
  }): EmailDeliverySummary {
    return {
      id: d.id, reportId: d.report_id, recipientEmail: d.recipient_email,
      subject: d.subject, message: d.message, provider: d.provider,
      providerMessageId: d.provider_message_id, status: d.status,
      failureReason: d.failure_reason, failureDetail: d.failure_detail,
      retryCount: d.retry_count, createdAt: d.created_at,
      submittedAt: d.submitted_at, deliveredAt: d.delivered_at,
    };
  }

  async previewEmail(input: {
    reportId: string;
    recipientEmail: string;
    subject?: string | null;
    message?: string | null;
    retryOfDeliveryId?: string | null;
    language?: string | null;
  }): Promise<EmailPreviewResult> {
    const data = await this.request<{
      delivery_id: string; confirmation_token: string; expires_at: string;
      preview: {
        report_id: string; attachment_filename: string; attachment_size_bytes: number;
        recipient_email: string; subject: string; message: string | null; language?: string;
      };
    }>("/email/preview", {
      method: "POST",
      body: JSON.stringify({
        report_id: input.reportId,
        recipient_email: input.recipientEmail,
        subject: input.subject ?? null,
        message: input.message ?? null,
        retry_of_delivery_id: input.retryOfDeliveryId ?? null,
        language: input.language ?? undefined,
      }),
    });
    return {
      deliveryId: data.delivery_id,
      confirmationToken: data.confirmation_token,
      expiresAt: data.expires_at,
      preview: {
        reportId: data.preview.report_id,
        attachmentFilename: data.preview.attachment_filename,
        attachmentSizeBytes: data.preview.attachment_size_bytes,
        recipientEmail: data.preview.recipient_email,
        subject: data.preview.subject,
        message: data.preview.message,
        language: data.preview.language ?? "en",
      },
    };
  }

  async confirmEmail(confirmationToken: string): Promise<EmailDeliverySummary> {
    const data = await this.request<{
      id: string; report_id: string | null; recipient_email: string; subject: string;
      message: string | null; provider: string; provider_message_id: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null;
    }>("/email/confirm", {
      method: "POST",
      body: JSON.stringify({ confirmation_token: confirmationToken }),
    });
    return this.mapDelivery(data);
  }

  async sendEmail(
    confirmationToken: string,
    idempotencyKey?: string,
  ): Promise<EmailDeliverySummary> {
    const data = await this.request<{
      id: string; report_id: string | null; recipient_email: string; subject: string;
      message: string | null; provider: string; provider_message_id: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null;
    }>("/email/send", {
      method: "POST",
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      body: JSON.stringify({ confirmation_token: confirmationToken }),
    });
    return this.mapDelivery(data);
  }

  async listEmailDeliveries(reportId?: string): Promise<EmailDeliverySummary[]> {
    const path = reportId
      ? `/email/deliveries?report_id=${encodeURIComponent(reportId)}`
      : "/email/deliveries";
    const data = await this.request<Array<{
      id: string; report_id: string | null; recipient_email: string; subject: string;
      message: string | null; provider: string; provider_message_id: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null;
    }>>(path);
    return data.map((d) => this.mapDelivery(d));
  }


  private mapWhatsAppDelivery(d: {
    id: string; report_id: string | null; recipient_phone: string;
    message: string | null; provider: string; provider_message_id: string | null;
    provider_media_id: string | null; template_name: string | null;
    status: string; failure_reason: string | null; failure_detail: string | null;
    retry_count: number; created_at: string | null; submitted_at: string | null;
    delivered_at: string | null; read_at: string | null;
  }): WhatsAppDeliverySummary {
    return {
      id: d.id, reportId: d.report_id, recipientPhone: d.recipient_phone,
      message: d.message, provider: d.provider,
      providerMessageId: d.provider_message_id, providerMediaId: d.provider_media_id,
      templateName: d.template_name, status: d.status,
      failureReason: d.failure_reason, failureDetail: d.failure_detail,
      retryCount: d.retry_count, createdAt: d.created_at,
      submittedAt: d.submitted_at, deliveredAt: d.delivered_at, readAt: d.read_at,
    };
  }

  async previewWhatsApp(input: {
    reportId: string;
    recipientPhone: string;
    message?: string | null;
    retryOfDeliveryId?: string | null;
    language?: string | null;
  }): Promise<WhatsAppPreviewResult> {
    const data = await this.request<{
      delivery_id: string; confirmation_token: string; expires_at: string;
      preview: {
        report_id: string; attachment_filename: string; attachment_size_bytes: number;
        recipient_phone: string; message: string | null;
        template_name: string | null; messaging_note: string; language?: string;
      };
    }>("/whatsapp/preview", {
      method: "POST",
      body: JSON.stringify({
        report_id: input.reportId,
        recipient_phone: input.recipientPhone,
        message: input.message ?? null,
        retry_of_delivery_id: input.retryOfDeliveryId ?? null,
        language: input.language ?? undefined,
      }),
    });
    return {
      deliveryId: data.delivery_id,
      confirmationToken: data.confirmation_token,
      expiresAt: data.expires_at,
      preview: {
        reportId: data.preview.report_id,
        attachmentFilename: data.preview.attachment_filename,
        attachmentSizeBytes: data.preview.attachment_size_bytes,
        recipientPhone: data.preview.recipient_phone,
        message: data.preview.message,
        templateName: data.preview.template_name,
        messagingNote: data.preview.messaging_note,
        language: data.preview.language ?? "en",
      },
    };
  }

  async confirmWhatsApp(confirmationToken: string): Promise<WhatsAppDeliverySummary> {
    const data = await this.request<{
      id: string; report_id: string | null; recipient_phone: string;
      message: string | null; provider: string; provider_message_id: string | null;
      provider_media_id: string | null; template_name: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null; read_at: string | null;
    }>("/whatsapp/confirm", {
      method: "POST",
      body: JSON.stringify({ confirmation_token: confirmationToken }),
    });
    return this.mapWhatsAppDelivery(data);
  }

  async sendWhatsApp(
    confirmationToken: string,
    idempotencyKey?: string,
  ): Promise<WhatsAppDeliverySummary> {
    const data = await this.request<{
      id: string; report_id: string | null; recipient_phone: string;
      message: string | null; provider: string; provider_message_id: string | null;
      provider_media_id: string | null; template_name: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null; read_at: string | null;
    }>("/whatsapp/send", {
      method: "POST",
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
      body: JSON.stringify({ confirmation_token: confirmationToken }),
    });
    return this.mapWhatsAppDelivery(data);
  }

  async listWhatsAppDeliveries(reportId?: string): Promise<WhatsAppDeliverySummary[]> {
    const path = reportId
      ? `/whatsapp/deliveries?report_id=${encodeURIComponent(reportId)}`
      : "/whatsapp/deliveries";
    const data = await this.request<Array<{
      id: string; report_id: string | null; recipient_phone: string;
      message: string | null; provider: string; provider_message_id: string | null;
      provider_media_id: string | null; template_name: string | null;
      status: string; failure_reason: string | null; failure_detail: string | null;
      retry_count: number; created_at: string | null; submitted_at: string | null;
      delivered_at: string | null; read_at: string | null;
    }>>(path);
    return data.map((d) => this.mapWhatsAppDelivery(d));
  }

  // Step 4 extraction endpoints (snake_case DTOs mapped to camelCase).
  async getExtractionPages(documentId: string): Promise<ExtractedPageInfo[]> {
    const data = await this.request<{
      pages: Array<{
        id: string; page_number: number; extraction_method: string;
        extraction_status: string; normalized_text: string; char_count: number;
        ocr_engine: string | null; ocr_language: string | null;
        ocr_confidence: number | null; error_message: string | null;
      }>;
    }>(`/documents/${documentId}/pages?page=1&page_size=100`);
    return data.pages.map((p) => ({
      id: p.id,
      pageNumber: p.page_number,
      extractionMethod: p.extraction_method,
      extractionStatus: p.extraction_status,
      normalizedText: p.normalized_text,
      charCount: p.char_count,
      ocrEngine: p.ocr_engine,
      ocrLanguage: p.ocr_language,
      ocrConfidence: p.ocr_confidence,
      errorMessage: p.error_message,
    }));
  }

  async getExtractionSections(documentId: string): Promise<ExtractedSectionInfo[]> {
    const data = await this.request<Array<{
      id: string; title: string; category: string; start_page: number; end_page: number;
    }>>(`/documents/${documentId}/sections`);
    return data.map((s) => ({
      id: s.id, title: s.title, category: s.category,
      startPage: s.start_page, endPage: s.end_page,
    }));
  }

  async getExtractionClauses(documentId: string): Promise<ExtractedClauseInfo[]> {
    const data = await this.request<Array<{
      id: string; clause_number: string | null; category: string;
      text: string; page_number: number;
    }>>(`/documents/${documentId}/clauses?page=1&page_size=200`);
    return data.map((c) => ({
      id: c.id, clauseNumber: c.clause_number, category: c.category,
      text: c.text, pageNumber: c.page_number,
    }));
  }

  async getExtractedFields(documentId: string): Promise<ExtractedFieldInfo[]> {
    const data = await this.request<Array<{
      id: string; field_name: string; value: string | null;
      original_text: string | null; page_number: number | null;
      validation_status: string;
    }>>(`/documents/${documentId}/extracted-fields`);
    return data.map((f) => ({
      id: f.id, fieldName: f.field_name, value: f.value,
      originalText: f.original_text, pageNumber: f.page_number,
      validationStatus: f.validation_status,
    }));
  }

  async getExtractedTables(documentId: string): Promise<ExtractedTableInfo[]> {
    const data = await this.request<Array<{
      id: string; page_number: number; title: string | null;
      headers: string[] | null; rows: string[][] | null; validation_status: string;
    }>>(`/documents/${documentId}/tables`);
    return data.map((t) => ({
      id: t.id, pageNumber: t.page_number, title: t.title,
      headers: t.headers, rows: t.rows, validationStatus: t.validation_status,
    }));
  }

  async getProcessingStatusDetail(documentId: string): Promise<ProcessingStatusDetailInfo> {
    const data = await this.request<{
      document_status: string; extraction_status: string | null;
      processing_stage: string | null; error_message: string | null;
      analysis_id: string | null; ml_status: string | null; hybrid_status: string | null;
      logs: Array<{
        id: string; stage: string; status: string; message: string | null;
        page_number: number | null; created_at: string;
      }>;
    }>(`/documents/${documentId}/processing-status`);
    return {
      documentStatus: data.document_status,
      extractionStatus: data.extraction_status,
      processingStage: data.processing_stage,
      errorMessage: data.error_message,
      analysisId: data.analysis_id,
      mlStatus: data.ml_status,
      hybridStatus: data.hybrid_status,
      logs: data.logs.map((l) => ({
        id: l.id, stage: l.stage, status: l.status, message: l.message,
        pageNumber: l.page_number, createdAt: l.created_at,
      })),
    };
  }

  async reprocessDocument(documentId: string): Promise<void> {
    await this.request(`/documents/${documentId}/reprocess`, { method: "POST" });
  }

  // Step 5 ML endpoints (snake_case DTOs mapped to camelCase).
  async getMlResults(documentId: string): Promise<MlResultsInfo> {
    const data = await this.request<{
      document_id: string;
      ml_status: string;
      model_available: boolean;
      model_version: string | null;
      review_threshold: number | null;
      disclaimer: string;
      clauses: Array<{
        clause_id: string;
        clause_number: string | null;
        page_number: number;
        original_text: string;
        predicted_labels: Array<{ label: string; probability: number }>;
        top_candidate: { label: string; probability: number } | null;
        entities: Array<{ type: string; value: string; start: number; end: number }>;
        restriction: {
          is_restriction: boolean;
          matched_labels: string[];
          critical_labels: string[];
        };
        review_required: boolean;
        model_version: string | null;
      }>;
      total_clauses: number;
      clauses_with_predictions: number;
      clauses_review_required: number;
      restrictions_found: number;
    }>(`/documents/${documentId}/ml-results?page=1&page_size=200`);
    return {
      documentId: data.document_id,
      mlStatus: data.ml_status,
      modelAvailable: data.model_available,
      modelVersion: data.model_version,
      reviewThreshold: data.review_threshold,
      disclaimer: data.disclaimer,
      clauses: data.clauses.map((c) => ({
        clauseId: c.clause_id,
        clauseNumber: c.clause_number,
        pageNumber: c.page_number,
        originalText: c.original_text,
        predictedLabels: c.predicted_labels,
        topCandidate: c.top_candidate,
        entities: c.entities,
        isRestriction: c.restriction.is_restriction,
        matchedLabels: c.restriction.matched_labels,
        criticalLabels: c.restriction.critical_labels,
        reviewRequired: c.review_required,
        modelVersion: c.model_version,
      })),
      totalClauses: data.total_clauses,
      clausesWithPredictions: data.clauses_with_predictions,
      clausesReviewRequired: data.clauses_review_required,
      restrictionsFound: data.restrictions_found,
    };
  }

  async runMlAnalysis(documentId: string): Promise<void> {
    await this.request(`/documents/${documentId}/run-ml-analysis`, { method: "POST" });
  }

  // Step 6 hybrid endpoints (snake_case DTOs mapped to camelCase).
  async getHybridStatus(analysisId: string): Promise<HybridStatusInfo> {
    const d = await this.request<{
      hybrid_status: string; ml_status: string; extraction_status: string;
      findings_count: number; rule_executions_count: number; conflicts_count: number;
      review_required_count: number; unsupported_count: number;
    }>(`/analyses/${analysisId}/status`);
    return {
      hybridStatus: d.hybrid_status, mlStatus: d.ml_status, extractionStatus: d.extraction_status,
      findingsCount: d.findings_count, ruleExecutionsCount: d.rule_executions_count,
      conflictsCount: d.conflicts_count, reviewRequiredCount: d.review_required_count,
      unsupportedCount: d.unsupported_count,
    };
  }

  async getHybridSummary(analysisId: string): Promise<HybridSummaryInfo> {
    const d = await this.request<{
      hybrid_status: string;
      overview: { insurer: string | null; policy_name: string | null; policy_type: string | null; sum_insured: string | null; premium: string | null; policy_period: string | null };
      coverage: Array<{ category: string; title: string; extracted_value: string | null; page_number: number | null; validation_status: string }>;
      restrictions: Array<{ category: string; title: string; extracted_value: string | null; page_number: number | null; validation_status: string }>;
      information_gaps: Array<{ category: string; title: string; extracted_value: string | null; page_number: number | null; validation_status: string }>;
      conflicts_count: number; findings_count: number; review_required_count: number; disclaimer: string;
    }>(`/analyses/${analysisId}/summary`);
    const map = (x: { category: string; title: string; extracted_value: string | null; page_number: number | null; validation_status: string }) => ({
      category: x.category, title: x.title, extractedValue: x.extracted_value,
      pageNumber: x.page_number, validationStatus: x.validation_status,
    });
    return {
      hybridStatus: d.hybrid_status,
      overview: {
        insurer: d.overview.insurer, policyName: d.overview.policy_name, policyType: d.overview.policy_type,
        sumInsured: d.overview.sum_insured, premium: d.overview.premium, policyPeriod: d.overview.policy_period,
      },
      coverage: d.coverage.map(map), restrictions: d.restrictions.map(map), informationGaps: d.information_gaps.map(map),
      conflictsCount: d.conflicts_count, findingsCount: d.findings_count,
      reviewRequiredCount: d.review_required_count, disclaimer: d.disclaimer,
    };
  }

  async getHybridFindings(analysisId: string): Promise<HybridFindingInfo[]> {
    const d = await this.request<{
      items: Array<{
        id: string; category: string; title: string; summary: string;
        detailed_explanation: string; explanation_method: string;
        extracted_value: string | null; original_clause_text: string | null;
        supporting_excerpt: string | null; page_number: number | null;
        clause_id: string | null; rule_id: string | null;
        evidence_status: string; validation_status: string;
        requires_review: boolean; model_version: string | null;
      }>;
    }>(`/analyses/${analysisId}/findings?page=1&page_size=200`);
    return d.items.map((f) => ({
      id: f.id, category: f.category, title: f.title, summary: f.summary,
      detailedExplanation: f.detailed_explanation, explanationMethod: f.explanation_method,
      extractedValue: f.extracted_value, originalClauseText: f.original_clause_text,
      supportingExcerpt: f.supporting_excerpt, pageNumber: f.page_number,
      clauseId: f.clause_id, ruleId: f.rule_id, evidenceStatus: f.evidence_status,
      validationStatus: f.validation_status, requiresReview: f.requires_review,
      modelVersion: f.model_version,
    }));
  }

  async getHybridConflicts(analysisId: string): Promise<HybridConflictInfo[]> {
    const d = await this.request<{
      items: Array<{
        id: string; conflict_type: string; severity: string; description: string;
        resolution_status: string; requires_review: boolean;
      }>;
    }>(`/analyses/${analysisId}/conflicts`);
    return d.items.map((c) => ({
      id: c.id, conflictType: c.conflict_type, severity: c.severity,
      description: c.description, resolutionStatus: c.resolution_status,
      requiresReview: c.requires_review,
    }));
  }

  async runHybridAnalysis(documentId: string): Promise<void> {
    await this.request(`/documents/${documentId}/run-analysis`, { method: "POST" });
  }

  async submitFindingFeedback(
    analysisId: string,
    findingId: string,
    feedbackType: "helpful" | "unclear" | "evidence_mismatch" | "incorrect_explanation" | "missing_information",
    comment?: string,
  ): Promise<void> {
    await this.request(`/analyses/${analysisId}/findings/${findingId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ feedback_type: feedbackType, comment: comment ?? null }),
    });
  }
}

/** Singleton chosen by configuration. Mock is used until NEXT_PUBLIC_API_BASE_URL is set. */
export const api: PolicyLensApi = config.apiBaseUrl
  ? new HttpApiService(config.apiBaseUrl)
  : new MockApiService();

export const usingMockApi = !config.apiBaseUrl;
