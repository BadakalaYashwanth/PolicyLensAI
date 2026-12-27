"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Layers, RefreshCw, Sparkles, Tag } from "lucide-react";

export interface DocumentCategorizationData {
  document_id: string;
  analysis_id: string | null;
  insurance_category: string;
  document_type: string;
  confidence: number;
  confidence_level: "high" | "medium" | "low" | "uncertain" | string;
  cluster_id: number;
  is_outlier: boolean;
  review_required: boolean;
  reviewed_by_user: boolean;
  top_keywords: string[];
  category_scores: Record<string, number>;
  type_scores: Record<string, number>;
  embedding_backend: string;
  cluster_method: string;
  explanation: string;
  updated_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api/v1";

function getAuthHeaders(): HeadersInit {
  if (typeof window === "undefined") return {};
  const token = window.localStorage.getItem("policylens_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function formatDocType(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function confidenceColor(level: string): string {
  if (level === "high") return "#0f766e";
  if (level === "medium") return "#b45309";
  if (level === "low") return "#c2410c";
  return "#6b7280";
}

export function CategorizationCard({ documentId }: { documentId: string }) {
  const [data, setData] = useState<DocumentCategorizationData | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchCategorization = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/documents/${documentId}/categorization`, {
        headers: getAuthHeaders(),
      });
      if (!res.ok) {
        throw new Error(`Status ${res.status}`);
      }
      const json: DocumentCategorizationData = await res.json();
      setData(json);
    } catch {
      setError("Automatic categorization is not available yet for this document.");
    } finally {
      setLoading(false);
    }
  };

  const rerun = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/documents/${documentId}/categorization/run`, {
        method: "POST",
        headers: getAuthHeaders(),
      });
      if (!res.ok) {
        throw new Error(`Status ${res.status}`);
      }
      const json: DocumentCategorizationData = await res.json();
      setData(json);
    } catch {
      setError("Failed to re-run unsupervised categorization.");
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    if (documentId) {
      void fetchCategorization();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [documentId]);

  if (loading) {
    return (
      <section className="card" style={{ padding: "1rem 1.25rem", marginBottom: "1rem" }}>
        <p style={{ margin: 0, color: "#64748b", fontSize: "0.9rem" }}>
          Detecting insurance category with unsupervised ML…
        </p>
      </section>
    );
  }

  if (error || !data) {
    return null;
  }

  const pct = Math.round(data.confidence * 100);
  const barColor = confidenceColor(data.confidence_level);
  const topScores = Object.entries(data.category_scores).slice(0, 4);

  return (
    <section
      className="card"
      style={{
        padding: "1.25rem",
        marginBottom: "1.25rem",
        border: data.review_required ? "1px solid #f59e0b" : "1px solid #e2e8f0",
        borderRadius: "12px",
        background: "#ffffff",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "0.75rem",
          flexWrap: "wrap",
          marginBottom: "0.75rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <Sparkles size={18} color="#0f766e" />
          <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 600 }}>
            Automatic Unsupervised Categorization
          </h3>
        </div>
        <button
          type="button"
          onClick={() => void rerun()}
          disabled={running}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "0.35rem",
            padding: "0.35rem 0.7rem",
            borderRadius: "8px",
            border: "1px solid #cbd5e1",
            background: "#f8fafc",
            fontSize: "0.8rem",
            cursor: running ? "not-allowed" : "pointer",
          }}
        >
          <RefreshCw size={13} />
          {running ? "Analyzing…" : "Re-analyze"}
        </button>
      </div>

      {data.review_required && (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.5rem",
            padding: "0.6rem 0.75rem",
            borderRadius: "8px",
            background: "#fffbeb",
            color: "#92400e",
            fontSize: "0.85rem",
            marginBottom: "0.75rem",
          }}
        >
          <AlertTriangle size={16} />
          <span>{data.explanation}</span>
        </div>
      )}

      {!data.review_required && (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.5rem",
            color: "#0f766e",
            fontSize: "0.85rem",
            marginBottom: "0.75rem",
          }}
        >
          <CheckCircle2 size={16} />
          <span>{data.explanation}</span>
        </div>
      )}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
          gap: "0.75rem",
          marginBottom: "0.9rem",
        }}
      >
        <div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>Insurance Category</div>
          <div style={{ fontWeight: 600, fontSize: "0.95rem" }}>{data.insurance_category}</div>
        </div>
        <div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>Document Type</div>
          <div style={{ fontWeight: 600, fontSize: "0.95rem" }}>
            {formatDocType(data.document_type)}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
            Confidence ({data.confidence_level})
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginTop: "0.2rem" }}>
            <div
              style={{
                flex: 1,
                height: "8px",
                background: "#e2e8f0",
                borderRadius: "999px",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${pct}%`,
                  height: "100%",
                  background: barColor,
                }}
              />
            </div>
            <span style={{ fontWeight: 600, fontSize: "0.85rem", color: barColor }}>
              {pct}%
            </span>
          </div>
        </div>
        <div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>Cluster</div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.35rem", fontSize: "0.9rem" }}>
            <Layers size={14} color="#64748b" />
            <span>
              {data.cluster_id >= 0 ? `Cluster #${data.cluster_id}` : "Singleton / Outlier"}
            </span>
          </div>
        </div>
      </div>

      {data.top_keywords.length > 0 && (
        <div style={{ marginBottom: "0.75rem" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.35rem",
              fontSize: "0.75rem",
              color: "#64748b",
              marginBottom: "0.35rem",
            }}
          >
            <Tag size={12} />
            <span>Key TF-IDF Terms</span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            {data.top_keywords.map((kw) => (
              <span
                key={kw}
                style={{
                  padding: "0.2rem 0.55rem",
                  borderRadius: "999px",
                  background: "#f1f5f9",
                  color: "#334155",
                  fontSize: "0.78rem",
                }}
              >
                {kw}
              </span>
            ))}
          </div>
        </div>
      )}

      {topScores.length > 0 && (
        <div style={{ fontSize: "0.78rem", color: "#64748b" }}>
          Top similarity scores:{" "}
          {topScores.map(([name, score]) => `${name} (${score.toFixed(2)})`).join(" · ")}
        </div>
      )}
    </section>
  );
}
