"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FileText, Search, Trash2, ArrowRight, FlaskConical } from "lucide-react";
import { api, usingMockApi } from "@/lib/api";
import type { DocumentStatus, DocumentSummary } from "@/lib/types";
import { EmptyState, ErrorState, LoadingState, SampleDataNotice } from "@/components/ui/States";

type StatusFilter = "all" | DocumentStatus;
type SortOrder = "newest" | "oldest";

function statusBadge(status: DocumentStatus) {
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

export default function PoliciesPage() {
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [deleteNotice, setDeleteNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const docs = await api.listPolicies();
      setDocuments(docs);
    } catch {
      setError("Your policies could not be loaded.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const visible = useMemo(() => {
    if (!documents) return [];
    const query = search.trim().toLowerCase();
    const filtered = documents.filter((d) => {
      const matchesSearch =
        !query ||
        d.documentName.toLowerCase().includes(query) ||
        (d.insurer ?? "").toLowerCase().includes(query);
      const matchesStatus = statusFilter === "all" || d.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
    return [...filtered].sort((a, b) =>
      sortOrder === "newest"
        ? b.uploadDate.localeCompare(a.uploadDate)
        : a.uploadDate.localeCompare(b.uploadDate),
    );
  }, [documents, search, statusFilter, sortOrder]);

  const handleDelete = async (id: string) => {
    try {
      await api.deleteDocument?.(id);
      setDocuments((prev) => (prev ? prev.filter((d) => d.id !== id) : prev));
      setDeleteNotice(
        usingMockApi
          ? "Removed from this development list. Real deletion is handled by the backend (Step 3)."
          : "Document deleted.",
      );
    } catch {
      setDeleteNotice("This document could not be deleted right now.");
    } finally {
      setPendingDeleteId(null);
    }
  };

  return (
    <>
      <h2 className="page-heading">My Policies</h2>
      <p className="page-sub">
        Manage the insurance documents you have uploaded and open their analyses.
      </p>

      {usingMockApi && <SampleDataNotice what="The policy records" />}

      <section className="card" aria-labelledby="policies-heading">
        <h3 id="policies-heading" className="sr-only">Uploaded policies</h3>

        <div className="toolbar">
          <div className="grow">
            <label htmlFor="policy-search" className="field-label">Search policies</label>
            <div style={{ position: "relative" }}>
              <Search size={17} aria-hidden="true" style={{ position: "absolute", left: 10, top: 13, color: "var(--text-secondary)" }} />
              <input
                id="policy-search"
                type="search"
                className="input"
                style={{ paddingLeft: 36 }}
                placeholder="Search by document or insurer name"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>
          <div>
            <label htmlFor="policy-status-filter" className="field-label">Filter by status</label>
            <select
              id="policy-status-filter"
              className="select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            >
              <option value="all">All statuses</option>
              <option value="uploaded">Uploaded</option>
              <option value="processing">Processing</option>
              <option value="analyzed">Analysed</option>
              <option value="failed">Failed</option>
            </select>
          </div>
          <div>
            <label htmlFor="policy-sort" className="field-label">Sort by date</label>
            <select
              id="policy-sort"
              className="select"
              value={sortOrder}
              onChange={(e) => setSortOrder(e.target.value as SortOrder)}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </div>
        </div>

        {deleteNotice && (
          <p role="status" style={{ color: "var(--accent-dark)", marginTop: 0 }}>{deleteNotice}</p>
        )}

        {error ? (
          <ErrorState message={error} onRetry={load} />
        ) : documents === null ? (
          <LoadingState message="Loading your policies…" />
        ) : visible.length === 0 ? (
          <EmptyState
            title="No policies found"
            message={
              documents.length === 0
                ? "You have not uploaded any documents yet. Go to the Dashboard to analyse your first policy."
                : "No policies match your search or filter. Try different criteria."
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Document</th>
                  <th scope="col">Insurance provider</th>
                  <th scope="col">Upload date</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((doc) => (
                  <tr key={doc.id}>
                    <td data-label="Document">
                      <FileText size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 6, color: "var(--danger)" }} />
                      {doc.documentName}
                    </td>
                    <td data-label="Insurance provider">{doc.insurer ?? "Not found in the uploaded document."}</td>
                    <td data-label="Upload date">{doc.uploadDate}</td>
                    <td data-label="Status">{statusBadge(doc.status)}</td>
                    <td data-label="Actions">
                      <span style={{ display: "inline-flex", gap: 8, flexWrap: "wrap" }}>
                        <Link href={`/analysis/${doc.id}`} className="btn btn-secondary btn-sm" aria-label={`View analysis for ${doc.documentName}`}>
                          View Analysis <ArrowRight size={14} aria-hidden="true" />
                        </Link>
                        <Link href={`/documents/${doc.id}/extraction`} className="btn btn-secondary btn-sm" aria-label={`View extraction details for ${doc.documentName}`}>
                          Extraction <ArrowRight size={14} aria-hidden="true" />
                        </Link>
                        {pendingDeleteId === doc.id ? (
                          <>
                            <button type="button" className="btn btn-sm" style={{ background: "var(--danger)", color: "#fff" }} onClick={() => void handleDelete(doc.id)}>
                              Confirm delete
                            </button>
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPendingDeleteId(null)}>
                              Cancel
                            </button>
                          </>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setPendingDeleteId(doc.id)}
                            aria-label={`Delete ${doc.documentName}`}
                          >
                            <Trash2 size={14} aria-hidden="true" /> Delete
                          </button>
                        )}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {usingMockApi && documents !== null && documents.length > 0 && (
          <p style={{ display: "flex", gap: 8, alignItems: "center", color: "var(--text-secondary)", fontSize: "0.88rem" }}>
            <FlaskConical size={15} aria-hidden="true" /> Development build: records come from the mock service.
          </p>
        )}
      </section>
    </>
  );
}
