"use client";

import Link from "next/link";
import { CheckCircle2, Circle, Loader2, AlertTriangle, RotateCcw, FlaskConical } from "lucide-react";
import type { ProcessingStage, ProcessingStatusInfo } from "@/lib/types";

export const PROCESSING_STEPS: Array<{ stage: ProcessingStage; label: string }> = [
  { stage: "uploading", label: "Uploading document" },
  { stage: "reading", label: "Reading policy document" },
  { stage: "extracting", label: "Extracting insurance information" },
  { stage: "analysing", label: "Analysing benefits and limitations" },
  { stage: "preparing", label: "Preparing your report" },
];

const STAGE_ORDER: ProcessingStage[] = [
  "uploading", "reading", "extracting", "analysing", "preparing", "completed",
];

interface UploadStatusProps {
  status: ProcessingStatusInfo;
  documentId: string | null;
  onRetry: () => void;
}

export function UploadStatus({ status, documentId, onRetry }: UploadStatusProps) {
  const currentIndex = STAGE_ORDER.indexOf(status.stage);
  const isFailed = status.stage === "failed";
  const isCompleted = status.stage === "completed";

  return (
    <section className="card" aria-labelledby="processing-heading" aria-live="polite">
      <h2 id="processing-heading" className="section-title">
        Analysing Your Insurance Policy
      </h2>
      <p className="section-desc">{status.message}</p>

      {status.isMock && (
        <div className="notice" role="note">
          <FlaskConical size={18} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
          <span>
            <strong>Development mode:</strong> the backend is not connected yet, so these
            stages come from a clearly labelled mock service. No real analysis has run.
          </span>
        </div>
      )}

      {isFailed ? (
        <div className="empty-state" role="alert">
          <AlertTriangle size={36} style={{ color: "var(--danger)" }} aria-hidden="true" />
          <p style={{ fontWeight: 600, color: "var(--text)" }}>
            We could not finish analysing this document.
          </p>
          <p>{status.message}</p>
          <button type="button" className="btn btn-primary" style={{ width: "auto" }} onClick={onRetry}>
            <RotateCcw size={17} aria-hidden="true" /> Try again
          </button>
        </div>
      ) : (
        <ol className="stepper">
          {PROCESSING_STEPS.map(({ stage, label }) => {
            const idx = STAGE_ORDER.indexOf(stage);
            const done = currentIndex > idx || isCompleted;
            const active = currentIndex === idx && !isCompleted;
            return (
              <li key={stage} className={done ? "done" : active ? "active" : ""}>
                <span className="step-icon" aria-hidden="true">
                  {done ? (
                    <CheckCircle2 size={22} />
                  ) : active ? (
                    <Loader2 size={22} className="spinner" style={{ border: "none", animation: "spin 1s linear infinite" }} />
                  ) : (
                    <Circle size={20} />
                  )}
                </span>
                <span>
                  {label}
                  {active && <span className="sr-only"> (in progress)</span>}
                  {done && <span className="sr-only"> (completed)</span>}
                </span>
                {active && <span className="spinner" aria-hidden="true" />}
              </li>
            );
          })}
        </ol>
      )}

      {isCompleted && documentId && (
        <div style={{ marginTop: 20 }}>
          <Link href={`/analysis/${documentId}`} className="btn btn-primary" style={{ width: "auto" }}>
            View Analysis Results
          </Link>
        </div>
      )}
    </section>
  );
}
