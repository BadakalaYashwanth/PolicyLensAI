"use client";
import { useLanguage } from "@/components/layout/AppLayout";
import { t } from "@/lib/i18n";

import { useState } from "react";
import { HelpCircle, Copy, Check, ClipboardList } from "lucide-react";
import type { PolicyQuestion } from "@/lib/types";

interface QuestionsSectionProps {
  questions: PolicyQuestion[];
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function QuestionsSection({ questions }: QuestionsSectionProps) {
  const language = useLanguage();
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [copiedAll, setCopiedAll] = useState(false);
  const [copyError, setCopyError] = useState(false);

  const handleCopyOne = async (q: PolicyQuestion) => {
    setCopyError(false);
    const ok = await copyText(q.question);
    if (ok) {
      setCopiedId(q.id);
      setTimeout(() => setCopiedId(null), 2000);
    } else {
      setCopyError(true);
    }
  };

  const handleCopyAll = async () => {
    setCopyError(false);
    const text = questions.map((q, i) => `${i + 1}. ${q.question}`).join("\n");
    const ok = await copyText(text);
    if (ok) {
      setCopiedAll(true);
      setTimeout(() => setCopiedAll(false), 2000);
    } else {
      setCopyError(true);
    }
  };

  return (
    <section aria-labelledby="questions-heading">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap", marginTop: 28 }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          <h2 id="questions-heading" className="section-title" style={{ marginTop: 0 }}>
            <HelpCircle size={22} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 8, color: "var(--accent)" }} />
            {t(language, "questions_heading")}
          </h2>
          <p className="section-desc" style={{ marginBottom: 0 }}>
            Points that are unclear or missing in your document.
          </p>
        </div>
        {questions.length > 0 && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleCopyAll}>
            {copiedAll ? (
              <>
                <Check size={16} aria-hidden="true" /> Copied
              </>
            ) : (
              <>
                <ClipboardList size={16} aria-hidden="true" /> Copy All Questions
              </>
            )}
          </button>
        )}
      </div>

      {copyError && (
        <p className="field-error" role="alert">
          Copying was blocked by the browser. Please select the text and copy it manually.
        </p>
      )}

      <div style={{ marginTop: 16 }}>
        {questions.length === 0 ? (
          <p className="empty-state">No questions were generated for this document.</p>
        ) : (
          questions.map((q) => (
            <article className="question-item" key={q.id}>
              <p className="question-text">{q.question}</p>
              <p style={{ display: "flex", gap: 6, flexWrap: "wrap", margin: "0 0 6px" }}>
                {q.priority === "high" && <span className="badge badge-danger">High priority</span>}
                {q.priority === "medium" && <span className="badge badge-warning">Medium priority</span>}
                {q.priority === "low" && <span className="badge">Low priority</span>}
                {q.validationStatus === "conflicting" && (
                  <span className="badge badge-warning">Related to conflicting clauses</span>
                )}
                {q.pageNumber !== null && <span className="badge">Page {q.pageNumber}</span>}
              </p>
              <p className="question-reason">
                <strong>Why ask: </strong>
                {q.reason}
              </p>
              <p className="question-reason" style={{ marginBottom: 10 }}>
                {q.relatedCondition && (
                  <>
                    <strong>Related condition: </strong>
                    {q.relatedCondition}
                    {q.pageNumber !== null && <> (Page {q.pageNumber})</>}
                  </>
                )}
              </p>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => handleCopyOne(q)}
                aria-label={`Copy question: ${q.question}`}
              >
                {copiedId === q.id ? (
                  <>
                    <Check size={15} aria-hidden="true" /> Copied
                  </>
                ) : (
                  <>
                    <Copy size={15} aria-hidden="true" /> Copy
                  </>
                )}
              </button>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
