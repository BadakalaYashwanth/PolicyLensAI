"use client";

/**
 * Step 5 clause-inspection view.
 *
 * Shows ML predictions (labels, entities, restriction identification) next
 * to the ORIGINAL extracted clause text. Everything here is a model
 * prediction — clearly labelled, never presented as verified fact, and
 * explicitly NOT the final Pros/Cons assessment (that arrives in Step 7).
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  RefreshCw,
  ShieldAlert,
  Eye,
  BrainCircuit,
  Info,
} from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type { ClauseMlResultInfo, MlResultsInfo } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

interface MlPageProps {
  params: { id: string };
}

const LABEL_HUMAN: Record<string, string> = {
  coverage: "Coverage",
  exclusion: "Exclusion",
  waiting_period: "Waiting period",
  benefit: "Benefit",
  co_payment: "Co-payment",
  deductible: "Deductible",
  room_rent_limit: "Room rent limit",
  sub_limit: "Sub-limit",
  claim_condition: "Claim condition",
  definition: "Definition",
  renewal: "Renewal",
  cancellation: "Cancellation",
  premium: "Premium",
  limitation: "Limitation",
  other: "Other",
};

function humanLabel(label: string): string {
  return LABEL_HUMAN[label] ?? label.replace(/_/g, " ");
}

function pct(probability: number): string {
  return `${Math.round(probability * 100)}%`;
}

/** Render clause text with entity spans highlighted (<mark>). Spans come
 * from the backend extractor and are non-overlapping; if anything looks
 * off, fall back to plain text — the words themselves are never altered. */
function HighlightedText({ clause }: { clause: ClauseMlResultInfo }) {
  const text = clause.originalText;
  const entities = [...clause.entities].sort((a, b) => a.start - b.start);
  const valid = entities.filter(
    (e) => e.start >= 0 && e.end <= text.length && text.slice(e.start, e.end) === e.value,
  );
  if (valid.length === 0) return <>{text}</>;
  const parts: React.ReactNode[] = [];
  let cursor = 0;
  valid.forEach((e, i) => {
    if (e.start < cursor) return; // skip overlaps defensively
    if (e.start > cursor) parts.push(text.slice(cursor, e.start));
    parts.push(
      <mark key={`${e.type}-${e.start}-${i}`} title={`${humanLabel(e.type)}`}>
        {text.slice(e.start, e.end)}
      </mark>,
    );
    cursor = e.end;
  });
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <>{parts}</>;
}

export default function MlPage({ params }: MlPageProps) {
  const documentId = params.id;
  const [results, setResults] = useState<MlResultsInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [labelFilter, setLabelFilter] = useState("all");
  const [reviewOnly, setReviewOnly] = useState(false);
  const [restrictionsOnly, setRestrictionsOnly] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setResults(await api.getMlResults(documentId));
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "ML results could not be loaded.",
      );
    }
  }, [documentId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    setNotice(null);
    try {
      await api.runMlAnalysis(documentId);
      setNotice("Analysis started — refreshing predictions…");
      if (!usingMockApi) {
        for (let i = 0; i < 20; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          const fresh = await api.getMlResults(documentId).catch(() => null);
          if (fresh) setResults(fresh);
          if (fresh && (fresh.mlStatus === "completed" || fresh.mlStatus === "failed" || fresh.mlStatus === "unavailable")) {
            break;
          }
        }
      } else {
        await load();
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "ML analysis could not be started.");
    } finally {
      setRunning(false);
    }
  };

  const availableLabels = useMemo(() => {
    if (!results) return [];
    const seen = new Set<string>();
    for (const c of results.clauses) {
      for (const p of c.predictedLabels) seen.add(p.label);
      if (c.topCandidate) seen.add(c.topCandidate.label);
    }
    return Array.from(seen).sort();
  }, [results]);

  const visibleClauses = useMemo(() => {
    if (!results) return [];
    return results.clauses.filter((c) => {
      if (labelFilter !== "all" && !c.predictedLabels.some((p) => p.label === labelFilter)) {
        return false;
      }
      if (reviewOnly && !c.reviewRequired) return false;
      if (restrictionsOnly && !c.isRestriction) return false;
      return true;
    });
  }, [results, labelFilter, reviewOnly, restrictionsOnly]);

  if (error) {
    return (
      <section className="card">
        <ErrorState message={error} onRetry={load} />
      </section>
    );
  }

  if (!results) {
    return (
      <section className="card">
        <LoadingState message="Loading clause predictions…" />
      </section>
    );
  }

  const mlNotRun = results.mlStatus === "not_started";
  const mlUnavailable = results.mlStatus === "unavailable" || !results.modelAvailable;

  return (
    <>
      <Link href={`/documents/${documentId}/extraction`} className="btn btn-secondary btn-sm" style={{ width: "auto", marginBottom: 16 }}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to extraction review
      </Link>

      <h2 className="page-heading" style={{ marginBottom: 4 }}>
        <BrainCircuit size={22} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
        Clause Inspection (Model Predictions)
      </h2>
      <p className="page-sub" style={{ marginBottom: 14 }}>
        The original clause text from your document, with automated predictions
        beside it: what kind of clause it looks like, key amounts and dates
        found in it, and whether it restricts cover. Predictions help you find
        important clauses faster — always read the original text.
      </p>

      {usingMockApi && <SampleDataNotice what="The ML prediction samples" />}

      <div className="notice notice-info" role="status" style={{ marginBottom: 16 }}>
        <Info size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
        <span>
          <strong>Predictions, not verified facts.</strong> {results.disclaimer}{" "}
          This is not a final Pros/Cons assessment of the policy — that comes later.
        </span>
      </div>

      {notice && (
        <div className="notice notice-info" role="status">
          <span>{notice}</span>
        </div>
      )}

      <section className="card" aria-labelledby="ml-summary-heading">
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 240 }}>
            <h3 id="ml-summary-heading" className="section-title" style={{ marginTop: 0 }}>
              Analysis summary
            </h3>
            <p style={{ margin: "4px 0" }}>
              Status: <strong>{results.mlStatus}</strong>
              {results.modelVersion && <> · Model version: <strong>{results.modelVersion}</strong></>}
              {results.reviewThreshold != null && (
                <> · Review threshold: <strong>{Math.round(results.reviewThreshold * 100)}%</strong></>
              )}
            </p>
            <p style={{ margin: "4px 0", color: "var(--text-secondary)" }}>
              {results.totalClauses} clauses · {results.clausesWithPredictions} with predictions ·{" "}
              {results.clausesReviewRequired} needing review · {results.restrictionsFound} restriction(s) identified
            </p>
            {mlUnavailable && results.mlStatus !== "processing" && (
              <p style={{ color: "#8a5d10" }}>
                <ShieldAlert size={15} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
                The prediction model is not available right now. Your extracted text is unaffected — you can still read every clause below.
              </p>
            )}
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={handleRun}
            disabled={running || results.mlStatus === "processing"}
          >
            <RefreshCw size={15} aria-hidden="true" />{" "}
            {running || results.mlStatus === "processing"
              ? "Analysing…"
              : mlNotRun
                ? "Run ML analysis"
                : "Re-run ML analysis"}
          </button>
        </div>
      </section>

      {results.clauses.length > 0 && (
        <section className="card" aria-label="Clause filters">
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center" }}>
            <label>
              Predicted label:{" "}
              <select
                value={labelFilter}
                onChange={(e) => setLabelFilter(e.target.value)}
                aria-label="Filter by predicted label"
              >
                <option value="all">All labels</option>
                {availableLabels.map((l) => (
                  <option key={l} value={l}>{humanLabel(l)}</option>
                ))}
              </select>
            </label>
            <label>
              <input
                type="checkbox"
                checked={reviewOnly}
                onChange={(e) => setReviewOnly(e.target.checked)}
              />{" "}
              Needs review only
            </label>
            <label>
              <input
                type="checkbox"
                checked={restrictionsOnly}
                onChange={(e) => setRestrictionsOnly(e.target.checked)}
              />{" "}
              Restrictions only
            </label>
          </div>
        </section>
      )}

      {results.clauses.length === 0 ? (
        <section className="card">
          <EmptyState
            title="No clauses yet"
            message="ML predictions appear here after text extraction produces clauses. If extraction is still running, check back in a moment."
          />
        </section>
      ) : visibleClauses.length === 0 ? (
        <section className="card">
          <EmptyState
            title="No clauses match these filters"
            message="Try clearing the label filter or the review/restriction toggles."
          />
        </section>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {visibleClauses.map((clause) => (
            <article key={clause.clauseId} className="card" style={{ margin: 0 }}>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 8 }}>
                <strong>
                  {clause.clauseNumber ? `Clause ${clause.clauseNumber}` : "Clause"} · Page {clause.pageNumber}
                </strong>
                {clause.reviewRequired && (
                  <span className="badge badge-warning">
                    <Eye size={12} aria-hidden="true" /> Needs review
                  </span>
                )}
                {clause.isRestriction && (
                  <span className="badge badge-warning">
                    <ShieldAlert size={12} aria-hidden="true" /> Restriction identified
                  </span>
                )}
                {clause.criticalLabels.map((l) => (
                  <span key={l} className="badge">{humanLabel(l)}</span>
                ))}
              </div>

              <p style={{ margin: "0 0 10px", whiteSpace: "pre-wrap" }}>
                <HighlightedText clause={clause} />
              </p>

              <div style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: "0.92rem" }}>
                <div>
                  <strong>Predicted labels:</strong>{" "}
                  {clause.predictedLabels.length > 0 ? (
                    clause.predictedLabels.map((p) => (
                      <span key={p.label} className="badge" style={{ marginRight: 4 }}>
                        {humanLabel(p.label)} · {pct(p.probability)}
                      </span>
                    ))
                  ) : clause.topCandidate ? (
                    <span style={{ color: "var(--text-secondary)" }}>
                      No confident label. Closest match: {humanLabel(clause.topCandidate.label)} ({pct(clause.topCandidate.probability)}) — please review.
                    </span>
                  ) : (
                    <span style={{ color: "var(--text-secondary)" }}>No prediction{mlNotRun ? " yet — run ML analysis" : ""}.</span>
                  )}
                </div>
              </div>

              {clause.entities.length > 0 && (
                <p style={{ margin: "8px 0 0", fontSize: "0.92rem" }}>
                  <strong>Found in this clause:</strong>{" "}
                  {clause.entities.map((e, i) => (
                    <span key={`${e.type}-${e.start}-${i}`} className="badge badge-success" style={{ marginRight: 4 }}>
                      {humanLabel(e.type)}: {e.value}
                    </span>
                  ))}
                </p>
              )}

              {clause.isRestriction && (
                <p style={{ margin: "8px 0 0", fontSize: "0.92rem", color: "#8a5d10" }}>
                  This clause restricts cover
                  {clause.matchedLabels.length > 0 && (
                    <> ({clause.matchedLabels.map(humanLabel).join(", ")})</>
                  )}
                  . Read the original wording above before relying on it.
                </p>
              )}
              {clause.modelVersion && (
                <p style={{ margin: "6px 0 0", fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                  Prediction model v{clause.modelVersion}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  );
}
