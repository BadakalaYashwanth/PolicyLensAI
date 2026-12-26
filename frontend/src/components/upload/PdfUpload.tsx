"use client";

import { useRef, useState } from "react";
import { FileUp, ShieldCheck, AlertCircle, Loader2, SearchCheck } from "lucide-react";
import { ACCEPTED_PDF_MIME, config } from "@/lib/config";
import { FilePreview } from "./FilePreview";

interface PdfUploadProps {
  onAnalysed: (documentId: string) => void;
  onStartProcessing: () => void;
  isProcessing: boolean;
  onUpload: (file: File) => Promise<string>;
}

export function validatePdfFile(file: File): string | null {
  const isPdfExtension = /\.pdf$/i.test(file.name);
  const isPdfMime = file.type === ACCEPTED_PDF_MIME || file.type === "";
  if (!isPdfExtension || !isPdfMime) {
    return "Only PDF documents are accepted. Please choose a .pdf file.";
  }
  if (file.size === 0) {
    return "This file appears to be empty. Please choose a valid PDF document.";
  }
  if (file.size > config.maxUploadBytes) {
    return `This file is larger than the maximum allowed size of ${config.maxUploadMb} MB.`;
  }
  return null;
}

export function PdfUpload({
  onAnalysed,
  onStartProcessing,
  isProcessing,
  onUpload,
}: PdfUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  const handleFiles = (files: FileList | null) => {
    setError(null);
    if (!files || files.length === 0) return;
    const candidate = files[0];
    const validationError = validatePdfFile(candidate);
    if (validationError) {
      setSelectedFile(null);
      setError(validationError);
      return;
    }
    setSelectedFile(candidate);
  };

  const handleAnalyse = async () => {
    if (!selectedFile || uploading) return;
    setUploading(true);
    setError(null);
    onStartProcessing();
    try {
      const documentId = await onUpload(selectedFile);
      onAnalysed(documentId);
    } catch (err) {
      // Surface the backend's safe error message (e.g. duplicate document,
      // sign-in required, file too large) instead of a generic failure.
      setError(
        err instanceof Error && err.message
          ? err.message
          : "Upload could not be completed. Please check your connection and try again.",
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="card" aria-labelledby="upload-heading">
      <div
        className={`upload-zone${dragging ? " dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFiles(e.dataTransfer.files);
        }}
      >
        <FileUp size={44} className="upload-icon" aria-hidden="true" />
        <h3 id="upload-heading">Drop your insurance policy PDF here</h3>
        <p>or browse files from your device</p>
        <p>PDF documents only · Maximum size {config.maxUploadMb} MB</p>

        <input
          ref={inputRef}
          id="pdf-file-input"
          type="file"
          accept=".pdf,application/pdf"
          className="sr-only"
          onChange={(e) => handleFiles(e.target.files)}
          aria-label="Choose a PDF file to upload"
        />
        <label htmlFor="pdf-file-input" className="btn btn-primary" style={{ width: "auto", marginTop: 12 }}>
          Browse Files
        </label>

        {selectedFile && (
          <FilePreview
            file={selectedFile}
            onRemove={() => {
              setSelectedFile(null);
              setError(null);
              if (inputRef.current) inputRef.current.value = "";
            }}
          />
        )}

        {error && (
          <p className="field-error" role="alert">
            <AlertCircle size={17} aria-hidden="true" /> {error}
          </p>
        )}

        {selectedFile && !error && (
          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "auto", marginTop: 18 }}
            onClick={handleAnalyse}
            disabled={uploading || isProcessing}
          >
            {uploading ? (
              <>
                <Loader2 size={18} aria-hidden="true" /> Uploading…
              </>
            ) : (
              <>
                <SearchCheck size={18} aria-hidden="true" /> Upload and Analyse
              </>
            )}
          </button>
        )}

        <p className="privacy-note">
          <ShieldCheck size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
          <span>
            Your document is sent securely for analysis and is only accessible to you.
            Frontend checks are for convenience — the server always validates files again.
          </span>
        </p>
      </div>
    </section>
  );
}
