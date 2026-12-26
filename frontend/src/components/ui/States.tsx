import { AlertCircle, Inbox, RotateCcw } from "lucide-react";

export function LoadingState({ message = "Loading…" }: { message?: string }) {
  return (
    <div className="empty-state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" style={{ width: 28, height: 28 }} />
      <p>{message}</p>
    </div>
  );
}

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="empty-state" role="alert">
      <AlertCircle size={36} style={{ color: "var(--danger)" }} aria-hidden="true" />
      <p style={{ fontWeight: 600, color: "var(--text)" }}>Something went wrong</p>
      <p>{message}</p>
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          <RotateCcw size={15} aria-hidden="true" /> Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  message,
}: {
  title: string;
  message: string;
}) {
  return (
    <div className="empty-state">
      <Inbox size={36} aria-hidden="true" />
      <p style={{ fontWeight: 600, color: "var(--text)", marginBottom: 4 }}>{title}</p>
      <p style={{ marginTop: 0 }}>{message}</p>
    </div>
  );
}

export function SampleDataNotice({ what }: { what: string }) {
  return (
    <div className="notice" role="note">
      <span aria-hidden="true">🧪</span>
      <span>
        <strong>Sample data:</strong> {what} shown here is fictional and used only for
        development. No real policy has been analysed.
      </span>
    </div>
  );
}
