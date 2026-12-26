"use client";

/**
 * Step 6 technical inspection interface for the hybrid analysis engine.
 *
 * Shows engine status, policy summary, rule-derived findings with their
 * evidence, validation states and conflicts. Badges distinguish:
 * verified policy evidence · ML predictions · rule-derived results ·
 * explanations. This is NOT the final Pros/Cons experience (Step 7).
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  RefreshCw,
  ShieldAlert,
  Eye,
  Info,
  GitCompareArrows,
  SearchX,
} from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type {
  HybridConflictInfo,
  HybridFindingInfo,
  HybridStatusInfo,
  HybridSummaryInfo,
} from "@/lib/types";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

interface HybridPageProps {
  params: { id: string };
}

const CATEGORY_HUMAN: Record<string, string> = {
  coverage: "Coverage",
  exclusion: "Exclusion",
  waiting_period: "Waiting period",
  co_payment: "Co-payment",
  deductible: "Deductible",
  room_rent_limit: "Room rent limit",
  sub_limit: "Sub-limit",
  claim_condition: "Claim condition",
  limitation: "Limitation",
  missing_information: "Information not located",
};

function humanCategory(category: string): string {
  return CATEGORY_HUMAN[category] ?? category.replace(/_/g, " ");
}

function validationBadge(status: string) {
  if (status === "verified_excerpt") return <span className="badge badge-success">Evidence verified</span>;
  if (status === "partially_supported") return <span className="badge badge-warning">Partially supported</span>;
  if (status === "conflicting") return <span className="badge badge-warning">Conflicting evidence</span>;
  if (status === "unsupported") return <span className="badge">Unsupported — not a policy fact</span>;
  return <span className="badge badge-warning">Needs human review</span>;
}

function sourceBadges(f: HybridFindingInfo) {
  return (
    <>
      {f.evidenceStatus === "explicitly_stated" && <span className="badge badge-success">Policy evidence</span>}
      {f.evidenceStatus === "not_found" && <span className="badge">Not found in text</span>}
      <span className="badge">Rule: {f.ruleId ?? "—"}</span>
      <span className="badge">Explanation: {f.explanationMethod}</span>
      {f.modelVersion && <span className="badge">ML model v{f.modelVersion}</span>}
    </>
  );
}

export default function HybridPage({ params }: HybridPageProps) {
  const documentId = params.id;
  const [status, setStatus] = useState<HybridStatusInfo | null>(null);
  const [summary, setSummary] = useState<HybridSummaryInfo | null>(null);
  const [findings, setFindings] = useState<HybridFindingInfo[] | null>(null);
  const [conflicts, setConflicts] = useState<HybridConflictInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("all");

  const load = useCallback(async () => {
    setError(null);
    try {
      const detail = await api.getProcessingStatusDetail(documentId);
      const analysisId = detail.analysisId;
      if (!analysisId) {
        setStatus(null);
        setSummary(null);
        setFindings([]);
        setConflicts([]);
        return;
      }
      const [st, sm, fd, cf] = await Promise.all([
        api.getHybridStatus(analysisId),
        api.getHybridSummary(analysisId),
        api.getHybridFindings(analysisId),
        api.getHybridConflicts(analysisId),
      ]);
      setStatus(st);
      setSummary(sm);
      setFindings(fd);
      setConflicts(cf);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Hybrid analysis could not be loaded.");
    }
  }, [documentId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    setNotice(null);
    try {
      await api.runHybridAnalysis(documentId);
      setNotice("Analysis started — refreshing in a few seconds…");
      if (!usingMockApi) {
        for (let i = 0; i < 20; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          await load();
          const detail = await api.getProcessingStatusDetail(documentId).catch(() => null);
          if (detail?.hybridStatus === "completed" || detail?.hybridStatus === "failed") break;
        }
      } else {
        await load();
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Hybrid analysis could not be started.");
    } finally {
      setRunning(false);
    }
  };

  if (error) {
    return (
      <section className="card">
        <ErrorState message={error} onRetry={load} />
      </section>
    );
  }

  if (!status || !findings) {
    return (
      <section className="card">
        <LoadingState message="Loading hybrid analysis…" />
      </section>
    );
  }

  const categories = Array.from(new Set(findings.map((f) => f.category)));
  const visible = categoryFilter === "all"
    ? findings
    : findings.filter((f) => f.category === categoryFilter);
  const notStarted = status.hybridStatus === "not_started";

  return (
    <>
      <Link href={`/analysis/${documentId}`} className="btn btn-secondary btn-sm" style={{ width: "auto", marginBottom: 16 }}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to analysis
      </Link>

      <h2 className="page-heading" style={{ marginBottom: 4 }}>
        Hybrid Analysis Inspection
      </h2>
      <p className="page-sub" style={{ marginBottom: 14 }}>
        Technical view of the analysis engine: rules applied to the extracted
        text and ML predictions, each finding tied to its supporting clause
        and page. This is an inspection tool — the final Pros, Cons and
        Questions experience comes in the next step.
      </p>

      {usingMockApi && <SampleDataNotice what="The hybrid analysis samples" />}

      {summary && (
        <div className="notice notice-info" role="status" style={{ marginBottom: 16 }}>
          <Info size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
          <span>{summary.disclaimer}</span>
        </div>
      )}

      {notice && (
        <div className="notice notice-info" role="status">
          <span>{notice}</span>
        </div>
      )}

      <section className="card" aria-labelledby="hybrid-status-heading">
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 240 }}>
            <h3 id="hybrid-status-heading" className="section-title" style={{ marginTop: 0 }}>Engine status</h3>
            <p style={{ margin: "4px 0" }}>
              Hybrid: <strong>{status.hybridStatus}</strong> · ML: <strong>{status.mlStatus}</strong> · Extraction: <strong>{status.extractionStatus}</strong>
            </p>
            <p style={{ margin: "4px 0", color: "var(--text-secondary)" }}>
              {status.findingsCount} findings · {status.ruleExecutionsCount} rule executions ·{" "}
              {status.conflictsCount} conflict(s) · {status.reviewRequiredCount} needing review ·{" "}
              {status.unsupportedCount} unsupported
            </p>
            {notStarted && (
              <p style={{ color: "#8a5d10" }}>
                <ShieldAlert size={15} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
                Hybrid analysis has not run for this document yet. Extraction and ML results are unaffected.
              </p>
            )}
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleRun} disabled={running || status.hybridStatus === "processing"}>
            <RefreshCw size={15} aria-hidden="true" />{" "}
            {running || status.hybridStatus === "processing" ? "Analysing…" : notStarted ? "Run hybrid analysis" : "Re-run hybrid analysis"}
          </button>
        </div>
      </section>

      {summary && (findings.length > 0 || summary.overview.insurer) && (
        <section className="card" aria-labelledby="hybrid-overview-heading">
          <h3 id="hybrid-overview-heading" className="section-title" style={{ marginTop: 0 }}>Policy overview (from extracted fields)</h3>
          <p style={{ margin: "4px 0" }}>
            Insurer: <strong>{summary.overview.insurer ?? "Not found"}</strong>
            {summary.overview.policyName && <> · Policy: <strong>{summary.overview.policyName}</strong></>}
            {summary.overview.policyType && <> · Type: <strong>{summary.overview.policyType}</strong></>}
          </p>
          <p style={{ margin: "4px 0", color: "var(--text-secondary)" }}>
            Sum insured: {summary.overview.sumInsured ?? "Not found"} · Premium: {summary.overview.premium ?? "Not found"}
            {summary.overview.policyPeriod && <> · Period: {summary.overview.policyPeriod}</>}
          </p>
          <p style={{ margin: "8px 0 0", fontSize: "0.92rem" }}>
            Coverage items: {summary.coverage.length} · Restrictions: {summary.restrictions.length} · Information gaps: {summary.informationGaps.length}
          </p>
        </section>
      )}

      {conflicts.length > 0 && (
        <section className="card" aria-labelledby="hybrid-conflicts-heading">
          <h3 id="hybrid-conflicts-heading" className="section-title" style={{ marginTop: 0 }}>
            <GitCompareArrows size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} /> Potential conflicts — human review needed
          </h3>
          <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
            These policy statements may contradict each other. The engine does not decide which one wins.
          </p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {conflicts.map((c) => (
              <li key={c.id} style={{ marginBottom: 8 }}>
                <span className="badge badge-warning">{c.severity}</span>{" "}
                <strong>{humanCategory(c.conflictType)}</strong> — {c.description}{" "}
                <span className="badge">Status: {c.resolutionStatus}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {findings.length === 0 ? (
        <section className="card">
          <EmptyState
            title="No findings yet"
            message={notStarted
              ? "Run the hybrid analysis to generate evidence-backed findings from the extracted clauses."
              : "No rule matched and no information gaps were recorded for this document."}
          />
        </section>
      ) : (
        <>
          <section className="card" aria-label="Finding filters">
            <label>
              Category:{" "}
              <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} aria-label="Filter findings by category">
                <option value="all">All findings</option>
                {categories.map((c) => (
                  <option key={c} value={c}>{humanCategory(c)}</option>
                ))}
              </select>
            </label>
          </section>

          {visible.length === 0 ? (
            <section className="card">
              <EmptyState title="No findings in this category" message="Choose a different category filter." />
            </section>
          ) : (
            <div style={{ display: "grid", gap: 12 }}>
              {visible.map((f) => (
                <article key={f.id} className="card" style={{ margin: 0 }}>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 6 }}>
                    <strong>{humanCategory(f.category)} — {f.title}</strong>
                    {f.extractedValue && <span className="badge badge-success">{f.extractedValue}</span>}
                    {validationBadge(f.validationStatus)}
                    {f.requiresReview && (
                      <span className="badge badge-warning"><Eye size={12} aria-hidden="true" /> Review</span>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8, fontSize: "0.85rem" }}>
                    {sourceBadges(f)}
                    {f.pageNumber != null && <span className="badge">Page {f.pageNumber}</span>}
                  </div>
                  <p style={{ margin: "0 0 6px" }}>{f.summary}</p>
                  <p style={{ margin: "0 0 8px", color: "var(--text-secondary)", fontSize: "0.94rem" }}>{f.detailedExplanation}</p>
                  {f.supportingExcerpt && (
                    <blockquote style={{ margin: "0 0 4px", paddingLeft: 12, borderLeft: "3px solid var(--border)", color: "var(--text-secondary)" }}>
                      {f.supportingExcerpt}
                      {f.pageNumber != null && <span style={{ fontSize: "0.85rem" }}> (Page {f.pageNumber})</span>}
                    </blockquote>
                  )}
                  {f.evidenceStatus === "not_found" && (
                    <p style={{ margin: "4px 0 0", fontSize: "0.9rem", color: "#8a5d10" }}>
                      <SearchX size={13} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
                      Not located in the extracted text. This does not prove the policy lacks this condition.
                    </p>
                  )}
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
