"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { FileText, ArrowRight, Download, FlaskConical } from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type { AnalysisHistoryRecord } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

function statusBadge(status: AnalysisHistoryRecord["status"]) {
  switch (status) {
    case "analyzed":
      return <span className="badge badge-success">Analysed</span>;
    case "processing":
      return <span className="badge badge-info">Processing</span>;
    case "failed":
      return <span className="badge badge-danger">Failed</span>;
    default:
      return <span className="badge">Uploaded</span>;
  }
}

/**
 * Analysis History differs from My Policies: Policies manages uploaded
 * documents (search/filter/delete), while History is the record of completed
 * analysis runs and whether a downloadable report exists for each.
 */
export default function HistoryPage() {
  const [records, setRecords] = useState<AnalysisHistoryRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const history = await api.listHistory();
      setRecords(history);
    } catch {
      setError("Your analysis history could not be loaded.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <h2 className="page-heading">Analysis History</h2>
      <p className="page-sub">
        Every analysis you have run, with the date and whether a report is available.
      </p>

      {usingMockApi && <SampleDataNotice what="The history records" />}

      <section className="card" aria-labelledby="history-heading">
        <h3 id="history-heading" className="sr-only">Previous analyses</h3>

        {error ? (
          <ErrorState message={error} onRetry={load} />
        ) : records === null ? (
          <LoadingState message="Loading your analysis history…" />
        ) : records.length === 0 ? (
          <EmptyState
            title="No analysis history yet"
            message="Completed analyses will appear here. Upload a policy from the Dashboard to create your first record."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Document</th>
                  <th scope="col">Analysis date</th>
                  <th scope="col">Status</th>
                  <th scope="col">Report</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {records.map((record) => (
                  <tr key={record.id}>
                    <td data-label="Document">
                      <FileText size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 6, color: "var(--danger)" }} />
                      {record.documentName}
                    </td>
                    <td data-label="Analysis date">{record.analysisDate}</td>
                    <td data-label="Status">{statusBadge(record.status)}</td>
                    <td data-label="Report">
                      {record.reportAvailable ? (
                        <span className="badge badge-success">
                          <Download size={13} aria-hidden="true" /> Available
                        </span>
                      ) : (
                        <span className="badge">Not generated yet</span>
                      )}
                    </td>
                    <td data-label="Action">
                      <Link href={`/analysis/${record.id}`} className="btn btn-secondary btn-sm" aria-label={`View analysis for ${record.documentName}`}>
                        View Analysis <ArrowRight size={14} aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {usingMockApi && records !== null && records.length > 0 && (
          <p style={{ display: "flex", gap: 8, alignItems: "center", color: "var(--text-secondary)", fontSize: "0.88rem" }}>
            <FlaskConical size={15} aria-hidden="true" /> Development build: records come from the mock service.
          </p>
        )}
      </section>
    </>
  );
}
