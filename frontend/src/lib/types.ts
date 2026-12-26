/**
 * Shared TypeScript interfaces for PolicyLens AI (Step 2).
 * Mirrors the backend contracts defined in Step 1 planning docs
 * (docs/evidence-validation-plan.md, docs/database-change-plan.md).
 * Extend these as the Step 3 backend API contracts become final.
 */

export type EvidenceStatus =
  | "explicitly-stated"
  | "derived"
  | "partially-supported"
  | "not-found"
  | "requires-review";

export interface Evidence {
  pageNumber: number | null;
  clauseReference: string | null;
  supportingExcerpt: string | null;
  documentName: string;
  status: EvidenceStatus;
}

export interface Finding {
  id: string;
  kind: "pro" | "con";
  title: string;
  explanation: string;
  /** Why it matters (pros) / potential impact (cons). */
  importance: string;
  evidence: Evidence;
  /** Present only when the backend supplies a calibrated score. Never shown as proof of correctness. */
  confidenceScore?: number;
  /** Step 7 transparent priority (never derived from ML confidence). */
  priority?: "high" | "medium" | "low";
  /** Step 7 validation status: verified | partially_supported | requires_review | conflicting. */
  validationStatus?: string;
  category?: string;
  /** Backend analysis id — enables feedback + evidence navigation. */
  analysisId?: string;
  /** Step 14 localized twins; originals above stay untouched. */
  translatedTitle?: string | null;
  translatedExplanation?: string | null;
  translationStatus?: string | null;
  sourceLanguage?: string;
}

export interface PolicyOverviewInfo {
  insurer: string | null;
  policyName: string | null;
  policyType: string | null;
  sumInsured: string | null;
  premium: string | null;
  policyPeriod: string | null;
  waitingPeriods: string | null;
  copayment: string | null;
  importantConditions: string | null;
}

export interface PolicyQuestion {
  id: string;
  question: string;
  /** Step 14: original (English) question when `question` is localized. */
  originalQuestion?: string;
  translationStatus?: string | null;
  reason: string;
  relatedCondition: string | null;
  pageNumber: number | null;
  /** Step 7 transparent priority. */
  priority?: "high" | "medium" | "low";
  validationStatus?: string;
}

export interface AnalysisResult {
  id: string;
  /** Backend analysis id (Step 7+); `id` above is the document id. */
  analysisId?: string;
  documentName: string;
  isSampleData: boolean;
  /** True when the backend stored the document but Step 4+ pipeline has not
   *  produced analysis content yet (honest empty state, never fabricated). */
  pipelinePending?: boolean;
  /** Step 14: language results were localized into + provenance. */
  language?: string;
  translationStatus?: string;
  overview: PolicyOverviewInfo;
  pros: Finding[];
  cons: Finding[];
  questions: PolicyQuestion[];
}

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "analyzed"
  | "failed";

export interface DocumentSummary {
  id: string;
  documentName: string;
  insurer: string | null;
  uploadDate: string;
  status: DocumentStatus;
}

export interface AnalysisHistoryRecord {
  id: string;
  documentName: string;
  analysisDate: string;
  status: DocumentStatus;
  reportAvailable: boolean;
}

export type ProcessingStage =
  | "uploading"
  | "reading"
  | "extracting"
  | "analysing"
  | "preparing"
  | "completed"
  | "failed";

export interface ProcessingStatusInfo {
  stage: ProcessingStage;
  message: string;
  /** True when this status came from the development mock, not a backend. */
  isMock: boolean;
}

export interface EvidenceRef {
  clauseId?: string | null;
  pageNumber?: number | null;
  excerpt?: string | null;
  sectionName?: string | null;
  clauseCategory?: string | null;
  retrievalScore?: number | null;
}

/** Step 8 assistant evidence-status vocabulary (backend §4, snake_case). */
export type AssistantEvidenceStatus =
  | "explicitly_stated"
  | "derived"
  | "partially_supported"
  | "not_found"
  | "conflicting"
  | "requires_review";

export interface ChatMessageData {
  id: string;
  role: "user" | "assistant";
  content: string;
  sourcePage?: number | null;
  // Step 8 grounded-assistant fields (present on real backend replies)
  evidenceStatus?: AssistantEvidenceStatus | string | null;
  explanation?: string | null;
  evidence?: EvidenceRef[];
  limitations?: string[];
  followUps?: string[];
  intent?: string | null;
  /** Step 14: language this message was composed in. */
  language?: string;
  translationStatus?: string | null;
}

export interface AssistantConversationInfo {
  id: string;
  documentId: string;
  analysisId: string;
  title?: string | null;
  language?: string;
  initialSuggestions: string[];
}

export interface EmailPreviewRequest {
  recipientEmail: string;
  subject: string;
  optionalMessage: string;
}

export interface AuthUser {
  id: string;
  email: string;
}

export interface AuthResult {
  accessToken: string;
  user: AuthUser;
}

export interface WhatsAppPreviewRequest {
  phoneNumber: string;
  optionalMessage: string;
  deliveryMethod: "secure-link" | "attachment-note";
}

// --- Step 4 extraction review types ------------------------------------------

export interface ExtractedPageInfo {
  id: string;
  pageNumber: number;
  extractionMethod: string;
  extractionStatus: string;
  normalizedText: string;
  charCount: number;
  ocrEngine: string | null;
  ocrLanguage: string | null;
  ocrConfidence: number | null;
  errorMessage: string | null;
}

export interface ExtractedSectionInfo {
  id: string;
  title: string;
  category: string;
  startPage: number;
  endPage: number;
}

export interface ExtractedClauseInfo {
  id: string;
  clauseNumber: string | null;
  category: string;
  text: string;
  pageNumber: number;
}

export interface ExtractedFieldInfo {
  id: string;
  fieldName: string;
  value: string | null;
  originalText: string | null;
  pageNumber: number | null;
  validationStatus: "extracted" | "not_found" | "needs_review" | string;
}

export interface ExtractedTableInfo {
  id: string;
  pageNumber: number;
  title: string | null;
  headers: string[] | null;
  rows: string[][] | null;
  validationStatus: string;
}

export interface ProcessingLogInfo {
  id: string;
  stage: string;
  status: string;
  message: string | null;
  pageNumber: number | null;
  createdAt: string;
}

// --- Step 5 ML prediction types (predictions, NOT verified facts) -------------

export interface PredictedLabelInfo {
  label: string;
  probability: number;
}

export interface MlEntityInfo {
  type: string;
  value: string;
  start: number;
  end: number;
}

export interface ClauseMlResultInfo {
  clauseId: string;
  clauseNumber: string | null;
  pageNumber: number;
  originalText: string;
  predictedLabels: PredictedLabelInfo[];
  topCandidate: PredictedLabelInfo | null;
  entities: MlEntityInfo[];
  isRestriction: boolean;
  matchedLabels: string[];
  criticalLabels: string[];
  reviewRequired: boolean;
  modelVersion: string | null;
}

export interface MlResultsInfo {
  documentId: string;
  mlStatus: string;
  modelAvailable: boolean;
  modelVersion: string | null;
  reviewThreshold: number | null;
  disclaimer: string;
  clauses: ClauseMlResultInfo[];
  totalClauses: number;
  clausesWithPredictions: number;
  clausesReviewRequired: number;
  restrictionsFound: number;
}

export interface ProcessingStatusDetailInfo {
  documentStatus: string;
  extractionStatus: string | null;
  processingStage: string | null;
  errorMessage: string | null;
  logs: ProcessingLogInfo[];
  analysisId: string | null;
  mlStatus: string | null;
  hybridStatus: string | null;
}

// --- Step 6 hybrid engine types (technical inspection; NOT final Pros/Cons) ---

export interface HybridFindingInfo {
  id: string;
  category: string;
  title: string;
  summary: string;
  detailedExplanation: string;
  explanationMethod: string;
  extractedValue: string | null;
  originalClauseText: string | null;
  supportingExcerpt: string | null;
  pageNumber: number | null;
  clauseId: string | null;
  ruleId: string | null;
  evidenceStatus: string;
  validationStatus: string;
  requiresReview: boolean;
  modelVersion: string | null;
}

export interface HybridSummaryInfo {
  hybridStatus: string;
  overview: {
    insurer: string | null;
    policyName: string | null;
    policyType: string | null;
    sumInsured: string | null;
    premium: string | null;
    policyPeriod: string | null;
  };
  coverage: Array<{ category: string; title: string; extractedValue: string | null; pageNumber: number | null; validationStatus: string }>;
  restrictions: Array<{ category: string; title: string; extractedValue: string | null; pageNumber: number | null; validationStatus: string }>;
  informationGaps: Array<{ category: string; title: string; extractedValue: string | null; pageNumber: number | null; validationStatus: string }>;
  conflictsCount: number;
  findingsCount: number;
  reviewRequiredCount: number;
  disclaimer: string;
}

export interface HybridConflictInfo {
  id: string;
  conflictType: string;
  severity: string;
  description: string;
  resolutionStatus: string;
  requiresReview: boolean;
}

export interface HybridStatusInfo {
  hybridStatus: string;
  mlStatus: string;
  extractionStatus: string;
  findingsCount: number;
  ruleExecutionsCount: number;
  conflictsCount: number;
  reviewRequiredCount: number;
  unsupportedCount: number;
}
