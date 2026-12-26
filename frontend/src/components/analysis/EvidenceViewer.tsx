"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronUp, FileText, ExternalLink } from "lucide-react";
import type { Evidence, EvidenceStatus } from "@/lib/types";

export function evidenceStatusLabel(status: EvidenceStatus): string {
  switch (status) {
    case "explicitly-stated":
      return "Explicitly stated in policy";
    case "derived":
      return "Derived from stated conditions";
    case "partially-supported":
      return "Partially supported — please verify";
    case "not-found":
      return "Not found in the document";
    case "requires-review":
      return "Needs human review";
  }
}

export function evidenceBadgeClass(status: EvidenceStatus): string {
  switch (status) {
    case "explicitly-stated":
      return "badge badge-success";
    case "derived":
      return "badge badge-info";
    case "partially-supported":
      return "badge badge-warning";
    case "requires-review":
      return "badge badge-warning";
    case "not-found":
      return "badge badge-danger";
  }
}

interface EvidenceViewerProps {
  evidence: Evidence;
  headingId: string;
  /** When set (real backend), links to the extraction review at this page. */
  documentId?: string;
}

export function EvidenceViewer({ evidence, headingId, documentId }: EvidenceViewerProps) {
  const [open, setOpen] = useState(false);
  const panelId = `${headingId}-evidence`;

  return (
    <div>
      <button
        type="button"
        className="evidence-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? (
          <ChevronUp size={17} aria-hidden="true" />
        ) : (
          <ChevronDown size={17} aria-hidden="true" />
        )}
        {open ? "Hide evidence" : "Show evidence"}
      </button>

      {open && (
        <div className="evidence-box" id={panelId}>
          <strong>Supporting clause</strong>
          {evidence.supportingExcerpt ? (
            <blockquote>“{evidence.supportingExcerpt}”</blockquote>
          ) : (
            <p style={{ margin: "8px 0" }}>No supporting excerpt is available for this finding.</p>
          )}
          <div className="evidence-meta">
            <span>
              <FileText size={14} aria-hidden="true" /> {evidence.documentName}
            </span>
            <span>
              Page {evidence.pageNumber ?? "not available"}
            </span>
            {evidence.clauseReference && <span>{evidence.clauseReference}</span>}
            <span className={evidenceBadgeClass(evidence.status)}>
              {evidenceStatusLabel(evidence.status)}
            </span>
          </div>
          {documentId && evidence.pageNumber != null && (
            <p style={{ margin: "8px 0 0" }}>
              <Link
                href={`/documents/${documentId}/extraction?page=${evidence.pageNumber}`}
                className="btn btn-secondary btn-sm"
                style={{ width: "auto" }}
              >
                <ExternalLink size={13} aria-hidden="true" /> Open this page in the document
              </Link>
            </p>
          )}
        </div>
      )}
    </div>
  );
}
