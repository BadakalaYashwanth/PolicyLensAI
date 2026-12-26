"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { FlaskConical } from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type { AnalysisResult } from "@/lib/types";
import { PolicyOverview } from "@/components/analysis/PolicyOverview";
import { ProsSection } from "@/components/analysis/ProsSection";
import { ConsSection } from "@/components/analysis/ConsSection";
import { QuestionsSection } from "@/components/analysis/QuestionsSection";
import { ChatPanel } from "@/components/assistant/ChatPanel";
import { ReportActions } from "@/components/reports/ReportActions";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useLanguage } from "@/components/layout/AppLayout";
import { t } from "@/lib/i18n";

interface AnalysisPageProps {
  params: { id: string };
}

export default function AnalysisPage({ params }: AnalysisPageProps) {
  const language = useLanguage();
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const result = await api.getAnalysis(params.id, language);
      setAnalysis(result);
    } catch {
      setError("This analysis could not be loaded. It may not exist, or the backend may not be connected yet.");
    }
  }, [params.id, language]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) {
    return (
      <section className="card">
        <ErrorState message={error} onRetry={load} />
      </section>
    );
  }

  if (!analysis) {
    return (
      <section className="card">
        <LoadingState message="Loading your analysis…" />
      </section>
    );
  }

  const reportName = `PolicyLens AI analysis — ${analysis.documentName}`;

  return (
    <>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 240 }}>
          <h2 className="page-heading" style={{ marginBottom: 4 }}>{t(language, "analysis_title")}</h2>
          <p className="page-sub" style={{ marginBottom: 0 }}>
            Document: {analysis.documentName}
          </p>
        </div>
        {(analysis.isSampleData || usingMockApi) && (
          <span className="badge badge-sample">
            <FlaskConical size={13} aria-hidden="true" /> Sample data — development only
          </span>
        )}
        <Link href={`/documents/${analysis.id}/extraction`} className="btn btn-secondary btn-sm" style={{ width: "auto" }}>
          View Extraction Details
        </Link>
        <Link href={`/documents/${analysis.id}/ml`} className="btn btn-secondary btn-sm" style={{ width: "auto" }}>
          Clause Predictions
        </Link>
        <Link href={`/documents/${analysis.id}/hybrid`} className="btn btn-secondary btn-sm" style={{ width: "auto" }}>
          Hybrid Analysis
        </Link>
      </div>

      <div style={{ marginTop: 20, display: "flex", flexDirection: "column", gap: 18 }}>
        {analysis.pipelinePending && !analysis.isSampleData && (
          <div className="notice notice-info" role="status">
            <span aria-hidden="true">ℹ️</span>
            <span>
              <strong>Document stored — analysis content not generated yet.</strong>{" "}
              The backend has received and workflow-tracked your document. PDF
              extraction and analysis arrive in Step 4, so the fields below
              honestly show as not found rather than being guessed.
            </span>
          </div>
        )}
        {language !== "en" && !analysis.isSampleData && (
          <div className="notice notice-info" role="status">
            <span aria-hidden="true">ℹ️</span>
            <span>{t(language, "translation_disclaimer")} {t(language, "fallback_note")}</span>
          </div>
        )}
        <PolicyOverview overview={analysis.overview} />
        <ProsSection pros={analysis.pros} documentId={analysis.id} />
        <ConsSection cons={analysis.cons} documentId={analysis.id} />
        <QuestionsSection questions={analysis.questions} />
        <ChatPanel
          documentId={analysis.id}
          analysisId={analysis.analysisId ?? null}
          isMock={analysis.isSampleData || usingMockApi}
          listConversations={api.listAssistantConversations.bind(api)}
          createConversation={api.createAssistantConversation.bind(api)}
          getConversation={api.getAssistantConversation.bind(api)}
          sendMessage={api.sendAssistantMessage.bind(api)}
          deleteConversation={api.deleteAssistantConversation.bind(api)}
        />
        <ReportActions
          documentId={analysis.id}
          analysisId={analysis.analysisId ?? null}
          reportName={reportName}
          isMock={analysis.isSampleData || usingMockApi}
        />
        <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem", textAlign: "center" }}>
          PolicyLens AI explains what your uploaded document states. It does not replace
          advice from your insurer or an insurance advisor. Please confirm important
          details with your insurance provider before deciding.
        </p>
      </div>
    </>
  );
}
