"use client";
import { useLanguage } from "@/components/layout/AppLayout";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Mail,
  Paperclip,
  RotateCcw,
} from "lucide-react";
import { api, type EmailDeliverySummary, type EmailPreviewResult } from "@/lib/api";
import { Modal } from "./Modal";

interface EmailPreviewProps {
  reportId: string;
  reportLabel: string;
  onClose: () => void;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const DEFAULT_SUBJECT = "Your PolicyLens AI Insurance Analysis Report";

type Step = "form" | "preview" | "sending" | "done" | "failed";

function statusBadge(status: string) {
  switch (status) {
    case "delivered":
      return <span className="badge badge-success">Delivered</span>;
    case "accepted_by_provider":
      return <span className="badge badge-info">Accepted by provider</span>;
    case "bounced":
      return <span className="badge badge-warning">Bounced</span>;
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

export function EmailPreview({ reportId, reportLabel, onClose }: EmailPreviewProps) {
  const language = useLanguage();
  const [step, setStep] = useState<Step>("form");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [subject, setSubject] = useState(DEFAULT_SUBJECT);
  const [message, setMessage] = useState("");
  const [retryOfId, setRetryOfId] = useState<string | null>(null);
  const [preview, setPreview] = useState<EmailPreviewResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deliveries, setDeliveries] = useState<EmailDeliverySummary[]>([]);
  const sendingRef = useRef(false);

  const loadDeliveries = useCallback(async () => {
    try {
      setDeliveries(await api.listEmailDeliveries(reportId));
    } catch {
      setDeliveries([]);
    }
  }, [reportId]);

  useEffect(() => {
    void loadDeliveries();
  }, [loadDeliveries]);

  const handlePreview = async () => {
    setError(null);
    if (!EMAIL_PATTERN.test(recipientEmail.trim())) {
      setError("Please enter a valid recipient email address.");
      return;
    }
    if (!subject.trim()) {
      setError("Please enter an email subject.");
      return;
    }
    try {
      const result = await api.previewEmail({
        reportId,
        recipientEmail: recipientEmail.trim(),
        subject: subject.trim(),
        message: message.trim() || null,
        retryOfDeliveryId: retryOfId,
        language: language !== "en" ? language : undefined,
      });
      setPreview(result);
      setStep("preview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not prepare the email preview.");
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
      await api.confirmEmail(preview.confirmationToken);
      const idempotencyKey =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `send-${Date.now()}`;
      await api.sendEmail(preview.confirmationToken, idempotencyKey);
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

  const handleRetry = (delivery: EmailDeliverySummary) => {
    setRecipientEmail(delivery.recipientEmail);
    setSubject(delivery.subject);
    setMessage(delivery.message ?? "");
    setRetryOfId(delivery.id);
    setPreview(null);
    setError(null);
    setStep("form");
  };

  const busy = step === "sending";

  return (
    <Modal title="Send report by Email" onClose={onClose}>
      <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
        Sending <strong>{reportLabel}</strong> as a PDF attachment. Nothing is
        sent until you review the preview and click <strong>Confirm &amp; send email</strong>.
      </p>

      {step === "form" && (
        <>
          <div className="field">
            <label htmlFor="email-recipient" className="field-label">Recipient email</label>
            <input
              id="email-recipient"
              type="email"
              className="input"
              value={recipientEmail}
              onChange={(e) => setRecipientEmail(e.target.value)}
              placeholder="name@example.com"
              autoComplete="email"
            />
          </div>
          <div className="field">
            <label htmlFor="email-subject" className="field-label">Email subject</label>
            <input
              id="email-subject"
              type="text"
              className="input"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="email-message" className="field-label">Optional message</label>
            <textarea
              id="email-message"
              className="input"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Add a short note for the recipient (optional)"
            />
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={() => void handlePreview()}>
              <Mail size={17} aria-hidden="true" /> Preview email
            </button>
          </div>
        </>
      )}

      {(step === "preview" || step === "sending") && preview && (
        <>
          <div className="preview-box" aria-label="Email preview">
            <p><strong>Email preview</strong></p>
            <p><strong>To:</strong> {preview.preview.recipientEmail}</p>
            <p><strong>Subject:</strong> {preview.preview.subject}</p>
            {preview.preview.message && <p><strong>Message:</strong> {preview.preview.message}</p>}
            <p>
              <Paperclip size={14} aria-hidden="true" style={{ verticalAlign: "-2px" }} />{" "}
              <strong>Attachment:</strong> {preview.preview.attachmentFilename} (
              {formatSize(preview.preview.attachmentSizeBytes)})
            </p>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              This confirmation expires at {new Date(preview.expiresAt).toLocaleTimeString()}.
              It can be used once, only for this report and recipient.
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
                <Mail size={17} aria-hidden="true" />
              )}
              {busy ? "Sending…" : "Confirm & send email"}
            </button>
          </div>
        </>
      )}

      {step === "done" && (
        <>
          <div className="notice notice-info" role="status" style={{ marginBottom: 0 }}>
            <CheckCircle2 size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
            <span>
              The email provider accepted this message. That is not yet proof of
              delivery — the status below updates when the provider confirms
              delivery (or a bounce/failure).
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

      {(step === "form" || step === "preview") && error && step === "form" && (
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
                  <span style={{ fontSize: "0.9rem" }}>{d.recipientEmail}</span>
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
