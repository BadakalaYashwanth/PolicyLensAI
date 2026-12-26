"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  RefreshCw,
  FileText,
  AlertTriangle,
  CheckCircle2,
  SearchX,
} from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type {
  ExtractedClauseInfo,
  ExtractedFieldInfo,
  ExtractedPageInfo,
  ExtractedSectionInfo,
  ExtractedTableInfo,
  ProcessingStatusDetailInfo,
} from "@/lib/types";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

interface ExtractionPageProps {
  params: { id: string };
}

function humanFieldName(name: string): string {
  return name
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function fieldStatusBadge(status: string) {
  if (status === "extracted") return <span className="badge badge-success">Extracted</span>;
  if (status === "needs_review") return <span className="badge badge-warning">Needs review</span>;
  return (
    <span className="badge">
      <SearchX size={12} aria-hidden="true" /> Not found
    </span>
  );
}

export default function ExtractionPage({ params }: ExtractionPageProps) {
  const documentId = params.id;
  const [status, setStatus] = useState<ProcessingStatusDetailInfo | null>(null);
  const [pages, setPages] = useState<ExtractedPageInfo[] | null>(null);
  const [sections, setSections] = useState<ExtractedSectionInfo[]>([]);
  const [clauses, setClauses] = useState<ExtractedClauseInfo[]>([]);
  const [fields, setFields] = useState<ExtractedFieldInfo[]>([]);
  const [tables, setTables] = useState<ExtractedTableInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [selectedPage, setSelectedPage] = useState(0);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [reprocessing, setReprocessing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [st, pg, sec, cl, fd, tb] = await Promise.all([
        api.getProcessingStatusDetail(documentId),
        api.getExtractionPages(documentId),
        api.getExtractionSections(documentId),
        api.getExtractionClauses(documentId),
        api.getExtractedFields(documentId),
        api.getExtractedTables(documentId),
      ]);
      setStatus(st);
      setPages(pg);
      // Step 7 evidence deep-link: ?page=N preselects that page tab.
      try {
        const wanted = Number(new URLSearchParams(window.location.search).get("page"));
        if (wanted > 0) {
          const idx = pg.findIndex((p) => p.pageNumber === wanted);
          if (idx >= 0) setSelectedPage(idx);
        }
      } catch {
        // Non-browser environment — ignore.
      }
      setSections(sec);
      setClauses(cl);
      setFields(fd);
      setTables(tb);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Extraction details could not be loaded.",
      );
    }
  }, [documentId]);

  useEffect(() => {
    void load();
  }, [load]);

  const categories = useMemo(
    () => Array.from(new Set(clauses.map((c) => c.category))),
    [clauses],
  );
  const visibleClauses = useMemo(
    () =>
      categoryFilter === "all"
        ? clauses
        : clauses.filter((c) => c.category === categoryFilter),
    [clauses, categoryFilter],
  );

  const handleReprocess = async () => {
    setReprocessing(true);
    setNotice(null);
    try {
      await api.reprocessDocument(documentId);
      setNotice("Reprocessing started. Results will refresh shortly — reload this page in a few seconds.");
      // Light polling for completion (real backend only).
      if (!usingMockApi) {
        for (let i = 0; i < 20; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          const st = await api.getProcessingStatusDetail(documentId).catch(() => null);
          if (st && (st.documentStatus === "completed" || st.documentStatus === "review_required" || st.documentStatus === "failed")) {
            break;
          }
        }
      }
      await load();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Reprocessing could not be started.");
    } finally {
      setReprocessing(false);
    }
  };

  if (error) {
    return (
      <section className="card">
        <ErrorState message={error} onRetry={load} />
      </section>
    );
  }

  if (!status || !pages) {
    return (
      <section className="card">
        <LoadingState message="Loading extraction details…" />
      </section>
    );
  }

  const currentPage = pages[selectedPage];

  return (
    <>
      <Link href={`/analysis/${documentId}`} className="btn btn-secondary btn-sm" style={{ width: "auto", marginBottom: 16 }}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to analysis
      </Link>
      <Link href={`/documents/${documentId}/ml`} className="btn btn-secondary btn-sm" style={{ width: "auto", marginBottom: 16, marginLeft: 8 }}>
        View Clause Predictions
      </Link>

      <h2 className="page-heading" style={{ marginBottom: 4 }}>Document Extraction Review</h2>
      <p className="page-sub" style={{ marginBottom: 18 }}>
        Text, sections, clauses and fields extracted from your PDF — every item keeps
        its original page reference. Missing fields are shown as “Not found”, never guessed.
      </p>

      {usingMockApi && <SampleDataNotice what="The extraction records" />}

      {notice && (
        <div className="notice notice-info" role="status">
          <span>{notice}</span>
        </div>
      )}

      <section className="card" aria-labelledby="ext-status-heading">
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 220 }}>
            <h3 id="ext-status-heading" className="section-title" style={{ marginTop: 0 }}>Processing status</h3>
            <p style={{ margin: "4px 0" }}>
              Document: <strong>{status.documentStatus}</strong>
              {status.extractionStatus && (
                <> · Extraction: <strong>{status.extractionStatus}</strong></>
              )}
              {status.processingStage && (
                <> · Stage: <strong>{status.processingStage}</strong></>
              )}
            </p>
            {status.documentStatus === "review_required" && (
              <p style={{ color: "#8a5d10" }}>
                <AlertTriangle size={15} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
                Some pages need OCR review (see page details below).
              </p>
            )}
            {status.errorMessage && (
              <p className="field-error" role="alert">{status.errorMessage}</p>
            )}
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleReprocess} disabled={reprocessing}>
            <RefreshCw size={15} aria-hidden="true" /> {reprocessing ? "Reprocessing…" : "Reprocess document"}
          </button>
        </div>
        {status.logs.length > 0 && (
          <ul style={{ margin: "12px 0 0", paddingLeft: 18, color: "var(--text-secondary)", fontSize: "0.9rem" }}>
            {status.logs.map((log) => (
              <li key={log.id}>
                <strong>{log.stage}</strong> — {log.message ?? log.status}
                {log.pageNumber != null && <> (Page {log.pageNumber})</>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="ext-fields-heading" style={{ marginTop: 18 }}>
        <h3 id="ext-fields-heading" className="section-title">Extracted policy fields</h3>
        <p className="section-desc">Not found means the value was not explicitly present in the document extraction.</p>
        {fields.length === 0 ? (
          <EmptyState title="No fields extracted yet" message="Fields will appear here after processing completes." />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Field</th>
                  <th scope="col">Value</th>
                  <th scope="col">Page</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {fields.map((f) => (
                  <tr key={f.id}>
                    <td data-label="Field"><strong>{humanFieldName(f.fieldName)}</strong></td>
                    <td data-label="Value">{f.value ?? <span style={{ color: "var(--text-secondary)" }}>Not found in the uploaded document.</span>}</td>
                    <td data-label="Page">{f.pageNumber ?? "—"}</td>
                    <td data-label="Status">{fieldStatusBadge(f.validationStatus)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" aria-labelledby="ext-pages-heading" style={{ marginTop: 18 }}>
        <h3 id="ext-pages-heading" className="section-title">Extracted text by page</h3>
        {pages.length === 0 ? (
          <EmptyState title="No pages extracted yet" message="Page text will appear here after processing completes." />
        ) : (
          <>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }} role="tablist" aria-label="Document pages">
              {pages.map((p, i) => (
                <button
                  key={p.id}
                  type="button"
                  role="tab"
                  aria-selected={selectedPage === i}
                  className={`btn btn-sm ${selectedPage === i ? "btn-primary" : "btn-secondary"}`}
                  style={{ width: "auto" }}
                  onClick={() => setSelectedPage(i)}
                >
                  <FileText size={14} aria-hidden="true" /> Page {p.pageNumber}
                </button>
              ))}
            </div>
            {currentPage && (
              <div>
                <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem" }}>
                  Method: <strong>{currentPage.extractionMethod}</strong> · Status:{" "}
                  <strong>{currentPage.extractionStatus}</strong>
                  {currentPage.ocrEngine && <> · OCR: {currentPage.ocrEngine}</>}
                  {currentPage.ocrConfidence != null && <> · OCR confidence {currentPage.ocrConfidence}% (metadata only)</>}
                </p>
                {currentPage.errorMessage && (
                  <p className="field-error" role="alert">{currentPage.errorMessage}</p>
                )}
                <pre
                  style={{
                    whiteSpace: "pre-wrap",
                    wordBreak: "break-word",
                    background: "#f7f9fc",
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    padding: 16,
                    fontFamily: "inherit",
                    fontSize: "0.93rem",
                    maxHeight: 420,
                    overflowY: "auto",
                  }}
                >
                  {currentPage.normalizedText || "(No readable text extracted from this page.)"}
                </pre>
              </div>
            )}
          </>
        )}
      </section>

      <section className="card" aria-labelledby="ext-sections-heading" style={{ marginTop: 18 }}>
        <h3 id="ext-sections-heading" className="section-title">Detected sections</h3>
        {sections.length === 0 ? (
          <EmptyState title="No sections detected" message="Sections will appear here after processing completes." />
        ) : (
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {sections.map((s) => (
              <li key={s.id} style={{ padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
                <CheckCircle2 size={16} aria-hidden="true" style={{ color: "var(--success)", verticalAlign: "text-bottom", marginRight: 6 }} />
                <strong>{s.title}</strong>{" "}
                <span className="badge">{s.category}</span>{" "}
                <span style={{ color: "var(--text-secondary)", fontSize: "0.88rem" }}>
                  Pages {s.startPage}–{s.endPage}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="ext-clauses-heading" style={{ marginTop: 18 }}>
        <div style={{ display: "flex", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
          <h3 id="ext-clauses-heading" className="section-title" style={{ margin: 0, flex: 1 }}>Extracted clauses</h3>
          <div>
            <label htmlFor="clause-category" className="field-label">Filter by type</label>
            <select
              id="clause-category"
              className="select"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="all">All types</option>
              {categories.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
        </div>
        {visibleClauses.length === 0 ? (
          <EmptyState title="No clauses found" message="Clauses will appear here after processing completes." />
        ) : (
          <div style={{ marginTop: 14 }}>
            {visibleClauses.map((c) => (
              <article key={c.id} className="question-item">
                <p className="question-text" style={{ fontSize: "0.97rem" }}>
                  {c.clauseNumber ? <span>Clause {c.clauseNumber} · </span> : null}
                  {c.text}
                </p>
                <p className="question-reason" style={{ marginBottom: 0 }}>
                  <span className="badge">{c.category}</span>{" "}
                  <span className="badge badge-info">Page {c.pageNumber}</span>
                </p>
              </article>
            ))}
          </div>
        )}
      </section>

      {tables.length > 0 && (
        <section className="card" aria-labelledby="ext-tables-heading" style={{ marginTop: 18 }}>
          <h3 id="ext-tables-heading" className="section-title">Extracted tables</h3>
          {tables.map((t) => (
            <div key={t.id} style={{ marginBottom: 20 }}>
              <p style={{ margin: "0 0 8px" }}>
                <strong>Page {t.pageNumber}</strong>{" "}
                <span className="badge">{t.validationStatus === "ok" ? "Structured" : "Needs review"}</span>
              </p>
              <div className="table-wrap">
                <table className="data-table">
                  {t.headers && (
                    <thead>
                      <tr>{t.headers.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr>
                    </thead>
                  )}
                  <tbody>
                    {(t.rows ?? []).map((row, i) => (
                      <tr key={i}>{row.map((cell, j) => <td key={j} data-label={t.headers?.[j] ?? `Column ${j + 1}`}>{cell}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </section>
      )}
    </>
  );
}
