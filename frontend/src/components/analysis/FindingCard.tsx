"use client";

import { useState } from "react";
import { CheckCircle2, AlertTriangle, ThumbsUp, HelpCircle, SearchX, XCircle, PlusCircle } from "lucide-react";
import type { Finding } from "@/lib/types";
import { api } from "@/lib/api";
import { EvidenceViewer, evidenceStatusLabel, evidenceBadgeClass } from "./EvidenceViewer";

interface FindingCardProps {
  finding: Finding;
  documentId?: string;
}

const FEEDBACK_OPTIONS = [
  { type: "helpful" as const, label: "Helpful", Icon: ThumbsUp },
  { type: "unclear" as const, label: "Unclear", Icon: HelpCircle },
  { type: "evidence_mismatch" as const, label: "Evidence mismatch", Icon: SearchX },
  { type: "incorrect_explanation" as const, label: "Incorrect", Icon: XCircle },
  { type: "missing_information" as const, label: "Missing info", Icon: PlusCircle },
];

function priorityBadge(priority: string) {
  if (priority === "high") return <span className="badge badge-danger">High priority</span>;
  if (priority === "medium") return <span className="badge badge-warning">Medium priority</span>;
  return <span className="badge">Low priority</span>;
}

function validationChip(status: string) {
  if (status === "verified") return null; // evidence badge already says this
  if (status === "conflicting") return <span className="badge badge-danger">Conflicting clauses — verify</span>;
  if (status === "partially_supported") return <span className="badge badge-warning">Partially supported</span>;
  if (status === "requires_review") return <span className="badge badge-warning">Needs review</span>;
  return null;
}

export function FindingCard({ finding, documentId }: FindingCardProps) {
  const isPro = finding.kind === "pro";
  const Icon = isPro ? CheckCircle2 : AlertTriangle;
  const [feedbackSent, setFeedbackSent] = useState<string | null>(null);
  const [feedbackError, setFeedbackError] = useState(false);
  // Step 14: show the localized wording by default; the original policy
  // wording stays one toggle away (and in the evidence excerpt below).
  const [showOriginal, setShowOriginal] = useState(false);
  const hasTranslation =
    Boolean(finding.translatedTitle || finding.translatedExplanation) &&
    finding.translationStatus !== "fallback_english";
  const displayTitle = showOriginal || !finding.translatedTitle ? finding.title : finding.translatedTitle;
  const displayExplanation =
    showOriginal || !finding.translatedExplanation ? finding.explanation : finding.translatedExplanation;
  const isFallback =
    finding.translationStatus === "fallback_english" &&
    Boolean(finding.translatedTitle || finding.translatedExplanation);

  const handleFeedback = async (type: typeof FEEDBACK_OPTIONS[number]["type"]) => {
    if (!finding.analysisId) return;
    setFeedbackError(false);
    try {
      await api.submitFindingFeedback(finding.analysisId, finding.id, type);
      setFeedbackSent(type);
    } catch {
      setFeedbackError(true);
    }
  };

  return (
    <article className={`finding-card ${isPro ? "pro" : "con"}`}>
      <div className="finding-head">
        <Icon
          size={22}
          aria-hidden="true"
          style={{ color: isPro ? "var(--success)" : "var(--warning)", flex: "none", marginTop: 2 }}
        />
        <h3 className="finding-title">{displayTitle}</h3>
        {hasTranslation && !showOriginal && (
          <span className="badge" title="Machine translation — not a certified legal translation">
            Machine translation
          </span>
        )}
        {hasTranslation && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowOriginal((v) => !v)}
            aria-pressed={showOriginal}
          >
            {showOriginal ? "View translation" : "View original"}
          </button>
        )}
        <span className={evidenceBadgeClass(finding.evidence.status)}>
          {evidenceStatusLabel(finding.evidence.status)}
        </span>
        <span className="badge">
          {isPro ? "Benefit" : "Limitation"} · Page {finding.evidence.pageNumber ?? "—"}
        </span>
        {finding.priority && priorityBadge(finding.priority)}
        {finding.validationStatus && validationChip(finding.validationStatus)}
      </div>
      <p>{displayExplanation}</p>
      {isFallback && (
        <p className="why-matters" role="status">
          Machine translation was not available for this text, so the original wording is shown.
        </p>
      )}
      <p className="why-matters">
        <strong>{isPro ? "Why it matters: " : "Potential impact: "}</strong>
        {finding.importance}
      </p>
      <EvidenceViewer evidence={finding.evidence} headingId={finding.id} documentId={documentId} />

      {finding.analysisId && (
        <div style={{ marginTop: 10, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>Was this helpful?</span>
          {FEEDBACK_OPTIONS.map(({ type, label, Icon: FbIcon }) => (
            <button
              key={type}
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleFeedback(type)}
              disabled={feedbackSent !== null}
              aria-label={`Mark finding as ${label}`}
            >
              <FbIcon size={13} aria-hidden="true" /> {label}
            </button>
          ))}
          {feedbackSent && (
            <span role="status" style={{ fontSize: "0.85rem", color: "var(--success)" }}>
              Thanks — feedback recorded.
            </span>
          )}
          {feedbackError && (
            <span role="alert" style={{ fontSize: "0.85rem", color: "var(--danger)" }}>
              Could not save feedback.
            </span>
          )}
        </div>
      )}
    </article>
  );
}
