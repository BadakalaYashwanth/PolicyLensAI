import Link from "next/link";
import { ExternalLink, FileText } from "lucide-react";
import type { ChatMessageData } from "@/lib/types";

interface ChatMessageProps {
  message: ChatMessageData;
  documentId?: string;
}

const STATUS_STYLES: Record<string, { badgeClass: string; label: string }> = {
  explicitly_stated: { badgeClass: "badge-success", label: "Explicitly stated in policy" },
  derived: { badgeClass: "badge-info", label: "Derived from policy wording" },
  partially_supported: { badgeClass: "badge-warning", label: "Partially supported — please verify" },
  requires_review: { badgeClass: "badge-warning", label: "Requires review" },
  not_found: { badgeClass: "badge-sample", label: "Not found in document" },
  conflicting: { badgeClass: "badge-danger", label: "Conflicting clauses found" },
};

export function ChatMessage({ message, documentId }: ChatMessageProps) {
  const isUser = message.role === "user";
  const status = !isUser && message.evidenceStatus ? STATUS_STYLES[message.evidenceStatus] : undefined;
  const evidence = message.evidence ?? [];

  return (
    <div className={`chat-row ${isUser ? "user" : "assistant"}`}>
      <div className="chat-bubble">
        <span className="sr-only">{isUser ? "You asked: " : "Assistant replied: "}</span>
        {message.content}

        {!isUser && status && (
          <span style={{ display: "block", marginTop: 8 }}>
            <span className={`badge ${status.badgeClass}`}>{status.label}</span>
          </span>
        )}

        {!isUser && message.language && message.language !== "en" && (
          <span style={{ display: "block", marginTop: 8 }}>
            <span className="badge" title="Machine translation — not a certified legal translation">
              Machine translation{message.translationStatus === "fallback_english" ? " unavailable — showing original wording" : ""}
            </span>
          </span>
        )}

        {!isUser && message.explanation && (
          <p style={{ margin: "8px 0 0", fontSize: "0.88rem", color: "var(--text-secondary)" }}>
            {message.explanation}
          </p>
        )}

        {!isUser && evidence.length > 0 && (
          <div style={{ marginTop: 10, borderTop: "1px solid var(--border)", paddingTop: 8 }}>
            <p style={{ margin: "0 0 6px", fontSize: "0.78rem", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em" }}>
              Evidence
            </p>
            <ul style={{ margin: 0, paddingLeft: 16, fontSize: "0.85rem" }}>
              {evidence.map((e, i) => (
                <li key={e.clauseId ?? i} style={{ marginBottom: 6 }}>
                  <q>{e.excerpt ?? ""}</q>
                  <span style={{ display: "block", marginTop: 2, color: "var(--text-secondary)", fontSize: "0.8rem" }}>
                    {e.sectionName ? `${e.sectionName} · ` : ""}
                    {e.pageNumber != null ? (
                      documentId ? (
                        <Link href={`/documents/${documentId}/extraction?page=${e.pageNumber}`}>
                          Page {e.pageNumber} <ExternalLink size={12} aria-hidden="true" />
                        </Link>
                      ) : (
                        <>Page {e.pageNumber}</>
                      )
                    ) : (
                      "Policy schedule"
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {!isUser && message.limitations && message.limitations.length > 0 && (
          <ul style={{ margin: "8px 0 0", paddingLeft: 16, fontSize: "0.82rem", color: "var(--text-secondary)" }}>
            {message.limitations.map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        )}

        {!isUser && !status && message.sourcePage != null && (
          <span className="chat-source">
            <FileText size={13} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} /> Source: Page {message.sourcePage}
          </span>
        )}
      </div>
    </div>
  );
}
