/**
 * Frontend runtime configuration.
 *
 * NEXT_PUBLIC_MAX_UPLOAD_MB must be kept identical to the backend upload
 * limit once the Step 3 backend exists. Frontend validation is a UX aid
 * only — the backend must always re-validate.
 */
export const config = {
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL || "",
  maxUploadMb: Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_MB || "10"),
  get maxUploadBytes() {
    return this.maxUploadMb * 1024 * 1024;
  },
} as const;

export const ACCEPTED_PDF_MIME = "application/pdf";
