import { FileText, X } from "lucide-react";

interface FilePreviewProps {
  file: File;
  onRemove: () => void;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

export function FilePreview({ file, onRemove }: FilePreviewProps) {
  return (
    <div className="file-preview" role="status" aria-live="polite">
      <FileText size={28} style={{ color: "var(--danger)", flex: "none" }} aria-hidden="true" />
      <div className="meta">
        <div className="name">{file.name}</div>
        <div className="size">{formatFileSize(file.size)} · PDF document</div>
      </div>
      <button type="button" className="btn btn-secondary btn-sm" onClick={onRemove}>
        <X size={16} aria-hidden="true" /> Remove file
      </button>
    </div>
  );
}
