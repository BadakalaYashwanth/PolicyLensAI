"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { FileText, ArrowRight, FlaskConical } from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type { DocumentSummary, ProcessingStatusInfo } from "@/lib/types";
import { PdfUpload } from "@/components/upload/PdfUpload";
import { UploadStatus } from "@/components/upload/UploadStatus";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

function statusBadge(status: DocumentSummary["status"]) {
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

export default function DashboardPage() {
  const [recent, setRecent] = useState<DocumentSummary[] | null>(null);
  const [recentError, setRecentError] = useState<string | null>(null);

  const [processing, setProcessing] = useState<ProcessingStatusInfo | null>(null);
  const [documentId, setDocumentId] = useState<string | null>(null);
  const [processingFailed, setProcessingFailed] = useState(false);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const loadRecent = useCallback(async () => {
    setRecentError(null);
    try {
      const docs = await api.listRecentAnalyses();
      setRecent(docs);
    } catch {
      setRecentError("Recent analyses could not be loaded.");
    }
  }, []);

  useEffect(() => {
    void loadRecent();
    return () => {
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, [loadRecent]);

  const pollStatus = useCallback(async (id: string) => {
    try {
      const status = await api.getProcessingStatus(id);
      setProcessing(status);
      if (status.stage === "completed") {
        setProcessingFailed(false);
        return;
      }
      if (status.stage === "failed") {
        setProcessingFailed(true);
        return;
      }
      // Sensible polling interval for the real backend (Step 3 §8).
      pollRef.current = setTimeout(() => void pollStatus(id), 1500);
    } catch {
      setProcessing({
        stage: "failed",
        message: "Processing status could not be checked. Please try again.",
        isMock: usingMockApi,
      });
      setProcessingFailed(true);
    }
  }, []);

  const handleUpload = useCallback(
    async (file: File) => {
      const result = await api.uploadDocument(file);
      setDocumentId(result.documentId);
      void pollStatus(result.documentId);
      return result.documentId;
    },
    [pollStatus],
  );

  const handleRetry = () => {
    setProcessing(null);
    setProcessingFailed(false);
    setDocumentId(null);
  };

  return (
    <>
      <h2 className="page-heading">Understand Your Insurance Policy</h2>
      <p className="page-sub">
        Upload your insurance policy and discover its benefits, limitations and important
        questions to ask.
      </p>

      {usingMockApi && <SampleDataNotice what="The recent analyses list below" />}

      {!processing ? (
        <PdfUpload
          onAnalysed={() => undefined}
          // Do not switch to the processing screen until the upload itself
          // succeeds — otherwise a failed upload (401/409/413) would strand
          // the user on a stuck "Uploading…" screen with the real error
          // hidden inside the unmounted upload card. The upload button shows
          // its own Uploading… state meanwhile.
          onStartProcessing={() => undefined}
          isProcessing={false}
          onUpload={handleUpload}
        />
      ) : (
        <UploadStatus
          status={
            processingFailed
              ? { ...processing, stage: "failed" }
              : processing
          }
          documentId={documentId}
          onRetry={handleRetry}
        />
      )}

      <section className="card" aria-labelledby="recent-heading" style={{ marginTop: 18 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h2 id="recent-heading" className="section-title" style={{ margin: 0, flex: 1 }}>
            Recent Analyses
          </h2>
          {usingMockApi && (
            <span className="badge badge-sample">
              <FlaskConical size={13} aria-hidden="true" /> Sample data
            </span>
          )}
        </div>

        {recentError ? (
          <ErrorState message={recentError} onRetry={loadRecent} />
        ) : recent === null ? (
          <LoadingState message="Loading your recent analyses…" />
        ) : recent.length === 0 ? (
          <EmptyState
            title="No analyses yet"
            message="Upload a policy PDF above to see your first analysis here."
          />
        ) : (
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Document</th>
                  <th scope="col">Analysis date</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((doc) => (
                  <tr key={doc.id}>
                    <td data-label="Document">
                      <FileText size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 6, color: "var(--danger)" }} />
                      {doc.documentName}
                    </td>
                    <td data-label="Analysis date">{doc.uploadDate}</td>
                    <td data-label="Status">{statusBadge(doc.status)}</td>
                    <td data-label="Action">
                      <Link
                        href={`/analysis/${doc.id}`}
                        className="btn btn-secondary btn-sm"
                        aria-label={`View analysis for ${doc.documentName}`}
                      >
                        View Report <ArrowRight size={15} aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
