import type { Status } from "./types";

export const STATUS_LABEL: Record<Status, string> = {
  queued: "Queued",
  processing: "Processing",
  needs_review: "Needs review",
  approved: "Filed",
  failed: "Failed",
  rejected: "Rejected",
};

export const OCR_LABEL: Record<string, string> = {
  not_needed: "Text layer",
  used: "OCR",
  low_quality: "OCR, low quality",
  unavailable: "OCR unavailable",
  failed: "OCR failed",
};

export const ACCEPTED_TYPES = ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.docx,.txt";
