"use client";
import { useLanguage } from "@/components/layout/AppLayout";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  MessageCircle,
  Paperclip,
  RotateCcw,
} from "lucide-react";
import { api, type WhatsAppDeliverySummary, type WhatsAppPreviewResult } from "@/lib/api";
import { Modal } from "./Modal";

interface WhatsAppPreviewProps {
  reportId: string;
  reportLabel: string;
  onClose: () => void;
}

/** International number with country code (spaces/dashes tolerated). */
const E164_PATTERN = /^\+[1-9]\d{7,14}$/;

type Step = "form" | "preview" | "sending" | "done" | "failed";

function statusBadge(status: string) {
  switch (status) {
    case "read":
      return <span className="badge badge-success">Read</span>;
    case "delivered":
      return <span className="badge badge-success">Delivered</span>;
    case "sent":
      return <span className="badge badge-info">Sent</span>;
    case "accepted_by_provider":
      return <span className="badge badge-info">Accepted by provider</span>;
    case "uploading_media":
      return <span className="badge badge-info">Uploading…</span>;
    case "sending":
      return <span className="badge badge-info">Sending…</span>;
    case "failed":
      return <span className="badge badge-danger">Failed</span>;
    case "pending_confirmation":
      return <span className="badge badge-warning">Awaiting confirmation</span>;
    default:
      return <span className="badge badge-info">{status}</span>;
  }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(0)} KB`;
}

function normalizePhoneInput(value: string): string {
  return value.replace(/[\s\-().]/g, "");
}

export function WhatsAppPreview({ reportId, reportLabel, onClose }: WhatsAppPreviewProps) {
  const language = useLanguage();
  const [step, setStep] = useState<Step>("form");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [retryOfId, setRetryOfId] = useState<string | null>(null);
  const [preview, setPreview] = useState<WhatsAppPreviewResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deliveries, setDeliveries] = useState<WhatsAppDeliverySummary[]>([]);
  const sendingRef = useRef(false);

  const loadDeliveries = useCallback(async () => {
    try {
      setDeliveries(await api.listWhatsAppDeliveries(reportId));
    } catch {
      setDeliveries([]);
    }
  }, [reportId]);

  useEffect(() => {
    void loadDeliveries();
  }, [loadDeliveries]);

  const handlePreview = async () => {
    setError(null);
    const normalized = normalizePhoneInput(phone);
    if (!E164_PATTERN.test(normalized)) {
      setError(
        "Please enter a complete international phone number with country code, e.g. +919876543210.",
      );
      return;
    }
    try {
      const result = await api.previewWhatsApp({
        reportId,
        recipientPhone: normalized,
        message: message.trim() || null,
        retryOfDeliveryId: retryOfId,
        language: language !== "en" ? language : undefined,
      });
      setPreview(result);
      setStep("preview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not prepare the WhatsApp preview.");
    }
  };

  const handleConfirmAndSend = async () => {
    if (!preview || sendingRef.current) return;
    sendingRef.current = true;
    setError(null);
    setStep("sending");
    try {
      // Explicit user action on this button = the confirmation the
      // backend requires; confirm and send are two separate API steps.
      await api.confirmWhatsApp(preview.confirmationToken);
      const idempotencyKey =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `send-${Date.now()}`;
      await api.sendWhatsApp(preview.confirmationToken, idempotencyKey);
      setStep("done");
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} Nothing was delivered.`
          : "Sending failed. Nothing was delivered.",
      );
      setStep("failed");
    } finally {
      sendingRef.current = false;
      void loadDeliveries();
    }
  };

  const handleRetry = (delivery: WhatsAppDeliverySummary) => {
    setPhone(delivery.recipientPhone);
    setMessage(delivery.message ?? "");
    setRetryOfId(delivery.id);
    setPreview(null);
    setError(null);
    setStep("form");
  };

  const busy = step === "sending";

  return (
    <Modal title="Send report via WhatsApp" onClose={onClose}>
      <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
        Sending <strong>{reportLabel}</strong> as a WhatsApp document. Nothing is
        sent until you review the preview and click <strong>Confirm &amp; send via WhatsApp</strong>.
      </p>

      {step === "form" && (
        <>
          <div className="field">
            <label htmlFor="wa-phone" className="field-label">
              WhatsApp number (with country code)
            </label>
            <input
              id="wa-phone"
              type="tel"
              className="input"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+919876543210"
              autoComplete="tel"
              inputMode="tel"
            />
            <p style={{ fontSize: "0.82rem", color: "var(--text-secondary)", margin: "6px 0 0" }}>
              Include the country code (e.g. +91 for India, +1 for the US). The
              recipient should expect a message from PolicyLens AI; sending a
              report does not subscribe them to future messages.
            </p>
          </div>
          <div className="field">
            <label htmlFor="wa-message" className="field-label">Optional message</label>
            <textarea
              id="wa-message"
              className="input"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Add a short note for the recipient (optional)"
              maxLength={600}
            />
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={() => void handlePreview()}>
              <MessageCircle size={17} aria-hidden="true" /> Preview message
            </button>
          </div>
        </>
      )}

      {(step === "preview" || step === "sending") && preview && (
        <>
          <div className="preview-box" aria-label="WhatsApp preview">
            <p><strong>WhatsApp preview</strong></p>
            <p><strong>To:</strong> {preview.preview.recipientPhone}</p>
            <p><strong>Report:</strong> {reportLabel}</p>
            <p><strong>Report ID:</strong> {preview.preview.reportId}</p>
            {preview.preview.message && <p><strong>Message:</strong> {preview.preview.message}</p>}
            <p>
              <Paperclip size={14} aria-hidden="true" style={{ verticalAlign: "-2px" }} />{" "}
              <strong>Attachment:</strong> {preview.preview.attachmentFilename} (
              {formatSize(preview.preview.attachmentSizeBytes)})
            </p>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              {preview.preview.messagingNote}
            </p>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              This confirmation expires at {new Date(preview.expiresAt).toLocaleTimeString()}.
              It can be used once, only for this report and number.
            </p>
          </div>
          <div className="modal-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => { setStep("form"); setPreview(null); }}
              disabled={busy}
            >
              Back to edit
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleConfirmAndSend()}
              disabled={busy}
              aria-busy={busy}
            >
              {busy ? (
                <Loader2 size={17} aria-hidden="true" className="spin" />
              ) : (
                <MessageCircle size={17} aria-hidden="true" />
              )}
              {busy ? "Sending…" : "Confirm & send via WhatsApp"}
            </button>
          </div>
        </>
      )}

      {step === "done" && (
        <>
          <div className="notice notice-info" role="status" style={{ marginBottom: 0 }}>
            <CheckCircle2 size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
            <span>
              The WhatsApp provider accepted this message. That is not yet proof
              of delivery — the status below updates to sent, delivered and read
              as the provider confirms each step (or reports a failure).
            </span>
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-primary" onClick={onClose}>Done</button>
          </div>
        </>
      )}

      {step === "failed" && (
        <>
          <div
            className="notice"
            role="alert"
            style={{ background: "#fdeeee", borderColor: "#f3caca", color: "#8f1d17", marginBottom: 0 }}
          >
            <AlertCircle size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
            <span>{error}</span>
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>Close</button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => { setPreview(null); setError(null); setStep("form"); }}
            >
              <RotateCcw size={17} aria-hidden="true" /> Start again
            </button>
          </div>
        </>
      )}

      {step === "form" && error && (
        <p className="field-error" role="alert">
          <AlertCircle size={16} aria-hidden="true" /> {error}
        </p>
      )}

      {deliveries.length > 0 && (
        <div style={{ marginTop: 18 }}>
          <h3 style={{ margin: "0 0 8px", fontSize: "0.95rem" }}>Delivery history for this report</h3>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8 }}>
            {deliveries.map((d) => (
              <li
                key={d.id}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  padding: "8px 12px",
                  display: "flex",
                  flexWrap: "wrap",
                  gap: 8,
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <span style={{ minWidth: 0 }}>
                  {statusBadge(d.status)}{" "}
                  <span style={{ fontSize: "0.9rem" }}>{d.recipientPhone}</span>
                  <span style={{ color: "var(--text-secondary)", fontSize: "0.82rem" }}>
                    {" "}
                    · {d.createdAt ? new Date(d.createdAt).toLocaleString() : ""}
                    {d.failureReason ? ` · ${d.failureReason}` : ""}
                  </span>
                </span>
                {d.status === "failed" && step !== "sending" && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => handleRetry(d)}
                  >
                    <RotateCcw size={14} aria-hidden="true" /> Retry
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Modal>
  );
}
