"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  Info,
  Loader2,
  Mail,
  MessageCircle,
  Trash2,
} from "lucide-react";
import { api, type ReportSummary } from "@/lib/api";
import { useLanguage } from "@/components/layout/AppLayout";
import { EmailPreview } from "./EmailPreview";
import { WhatsAppPreview } from "./WhatsAppPreview";

interface ReportActionsProps {
  documentId: string;
  analysisId?: string | null;
  reportName: string;
  isMock?: boolean;
}

function statusBadge(report: ReportSummary) {
  switch (report.status) {
    case "ready":
      return <span className="badge badge-success">Ready</span>;
    case "failed":
      return <span className="badge badge-danger">Failed</span>;
    case "generating":
      return <span className="badge badge-info">Generating…</span>;
    default:
      return <span className="badge badge-info">Pending</span>;
  }
}

function formatSize(bytes: number | null): string | null {
  if (!bytes) return null;
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(0)} KB`;
}

export function ReportActions({ documentId, analysisId, reportName, isMock }: ReportActionsProps) {
  const language = useLanguage();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [generatingType, setGeneratingType] = useState<"full" | "executive" | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [whatsappReport, setWhatsappReport] = useState<ReportSummary | null>(null);
  const [emailReport, setEmailReport] = useState<ReportSummary | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.listReports(documentId);
      setReports(list);
      return list;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your reports.");
      return [];
    } finally {
      setLoading(false);
    }
  }, [documentId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Poll while any report is pending/generating (no fake progress — real status).
  const hasActive = reports.some((r) => r.status === "pending" || r.status === "generating");
  useEffect(() => {
    if (!hasActive) return;
    pollRef.current = setInterval(() => {
      void refresh();
    }, 2500);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [hasActive, refresh]);

  const handleGenerate = async (reportType: "full" | "executive") => {
    setError(null);
    setNotice(null);
    setGeneratingType(reportType);
    try {
      const created = await api.generateReport(documentId, reportType, analysisId ?? null, language);
      setReports((prev) => [created, ...prev]);
      setNotice(
        reportType === "executive"
          ? "Executive summary generation started. It will appear below when ready."
          : "Full report generation started. It will appear below when ready.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start report generation.");
    } finally {
      setGeneratingType(null);
    }
  };

  const handleDownload = async (report: ReportSummary) => {
    setError(null);
    setDownloadingId(report.id);
    try {
      await api.downloadReport(report.id);
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} No file was downloaded.`
          : "Download failed. No file was downloaded.",
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDelete = async (report: ReportSummary) => {
    setError(null);
    try {
      await api.deleteReport(report.id);
      setReports((prev) => prev.filter((r) => r.id !== report.id));
      setConfirmDeleteId(null);
      setNotice("Report deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete this report.");
    }
  };

  const busy = generatingType !== null;

  return (
    <section className="card" aria-labelledby="report-actions-heading">
      <h2 id="report-actions-heading" className="section-title">
        <FileText size={20} aria-hidden="true" style={{ verticalAlign: "-3px", marginRight: 8 }} />
        Report
      </h2>
      <p className="section-desc">
        Generate a PDF report of this analysis. The report is built only from the saved
        analysis above — it never invents details. Download is available only when the
        report is ready, and only to you.
      </p>

      {isMock ? (
        <div className="notice notice-info" role="status">
          <Info size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
          <span>PDF reports need the backend. Demo mode cannot generate them.</span>
        </div>
      ) : (
        <>
          <div className="report-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleGenerate("full")}
              disabled={busy || hasActive}
              aria-busy={generatingType === "full"}
            >
              {generatingType === "full" ? (
                <Loader2 size={18} aria-hidden="true" className="spin" />
              ) : (
                <FileText size={18} aria-hidden="true" />
              )}
              {generatingType === "full" ? "Generating full report…" : "Generate full report"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void handleGenerate("executive")}
              disabled={busy || hasActive}
              aria-busy={generatingType === "executive"}
            >
              {generatingType === "executive" ? (
                <Loader2 size={18} aria-hidden="true" className="spin" />
              ) : (
                <FileText size={18} aria-hidden="true" />
              )}
              {generatingType === "executive" ? "Generating summary…" : "Generate executive summary"}
            </button>
          </div>

          {error && (
            <div
              className="notice"
              role="alert"
              style={{ marginTop: 14, marginBottom: 0, background: "#fdeeee", borderColor: "#f3caca", color: "#8f1d17" }}
            >
              <AlertTriangle size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div className="notice notice-info" role="status" style={{ marginTop: 14, marginBottom: 0 }}>
              <CheckCircle2 size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
              <span>{notice}</span>
            </div>
          )}

          <div style={{ marginTop: 18 }}>
            <h3 style={{ margin: "0 0 8px", fontSize: "1rem" }}>Your reports</h3>
            {loading ? (
              <p style={{ color: "var(--text-secondary)", display: "flex", gap: 8, alignItems: "center" }}>
                <Loader2 size={16} aria-hidden="true" className="spin" /> Loading reports…
              </p>
            ) : reports.length === 0 ? (
              <p style={{ color: "var(--text-secondary)" }}>
                No reports yet. Generate a full report or an executive summary above.
              </p>
            ) : (
              <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 10 }}>
                {reports.map((report) => (
                  <li
                    key={report.id}
                    style={{
                      border: "1px solid var(--border)",
                      borderRadius: 10,
                      padding: "10px 14px",
                      display: "flex",
                      flexWrap: "wrap",
                      gap: 10,
                      alignItems: "center",
                      justifyContent: "space-between",
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <strong>
                          {report.reportType === "executive" ? "Executive summary" : "Full report"} · v{report.version}
                        </strong>
                        {statusBadge(report)}
                        {report.isStale && (
                          <span className="badge badge-warning" title="A newer analysis exists for this document">
                            Based on older analysis
                          </span>
                        )}
                      </div>
                      <div style={{ color: "var(--text-secondary)", fontSize: "0.85rem", marginTop: 2 }}>
                        {new Date(report.createdAt).toLocaleString()}
                        {formatSize(report.fileSizeBytes) ? ` · ${formatSize(report.fileSizeBytes)}` : ""}
                        {report.status === "failed" && report.errorMessage ? ` · ${report.errorMessage}` : ""}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      {report.status === "ready" && report.downloadAvailable ? (
                        <>
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => void handleDownload(report)}
                          disabled={downloadingId === report.id}
                        >
                          {downloadingId === report.id ? (
                            <Loader2 size={16} aria-hidden="true" className="spin" />
                          ) : (
                            <Download size={16} aria-hidden="true" />
                          )}
                          Download
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setEmailReport(report)}
                          aria-label={`Email ${report.reportType} report version ${report.version}`}
                        >
                          <Mail size={16} aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setWhatsappReport(report)}
                          aria-label={`WhatsApp ${report.reportType} report version ${report.version}`}
                        >
                          <MessageCircle size={16} aria-hidden="true" />
                        </button>
                        </>
                      ) : report.status === "failed" ? (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => void handleGenerate(report.reportType)}
                          disabled={busy}
                        >
                          Retry
                        </button>
                      ) : (
                        <button type="button" className="btn btn-secondary" disabled>
                          <Download size={16} aria-hidden="true" /> Download
                        </button>
                      )}
                      {confirmDeleteId === report.id ? (
                        <>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => void handleDelete(report)}
                            style={{ color: "#8f1d17", borderColor: "#f3caca" }}
                          >
                            Confirm delete
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => setConfirmDeleteId(null)}
                          >
                            Cancel
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setConfirmDeleteId(report.id)}
                          aria-label={`Delete ${report.reportType} report version ${report.version}`}
                        >
                          <Trash2 size={16} aria-hidden="true" />
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem", marginTop: 18 }}>
            Use the mail or WhatsApp button on a ready report to share it (preview +
            your explicit confirmation required in both cases) — nothing is sent
            without your confirmation.
          </p>
        </>
      )}

      {emailReport && (
        <EmailPreview
          reportId={emailReport.id}
          reportLabel={`${emailReport.reportType === "executive" ? "Executive summary" : "Full report"} v${emailReport.version} — ${reportName}`}
          onClose={() => setEmailReport(null)}
        />
      )}
      {whatsappReport && (
        <WhatsAppPreview
          reportId={whatsappReport.id}
          reportLabel={`${whatsappReport.reportType === "executive" ? "Executive summary" : "Full report"} v${whatsappReport.version} — ${reportName}`}
          onClose={() => setWhatsappReport(null)}
        />
      )}
    </section>
  );
}
