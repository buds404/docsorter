// Shapes returned by the DocuFlow API (see src/docuflow/web/schemas.py).

export type Status =
  | "queued"
  | "processing"
  | "needs_review"
  | "approved"
  | "failed"
  | "rejected";

export type FieldKind = "text" | "date" | "money" | "currency";

export interface Field {
  key: string;
  label: string;
  kind: FieldKind;
  value: string | null;
  original_value: string | null;
  found: boolean;
  confidence: number;
  page: number | null;
  source_text: string | null;
  uncertain: boolean;
  note: string | null;
  edited: boolean;
}

export interface DocEvent {
  id: number;
  kind: string;
  message: string;
  created_at: string;
  document_id: number | null;
  document_name: string | null;
}

export interface Page {
  number: number;
  text: string;
  ocr: boolean;
  ocr_confidence: number | null;
}

export interface DocumentSummary {
  id: number;
  original_name: string;
  file_kind: string | null;
  size_bytes: number;
  page_count: number | null;
  source: string;
  status: Status;
  category: string | null;
  category_label: string | null;
  confidence: number | null;
  low_confidence: boolean;
  uncertain_fields: number;
  provider: string | null;
  ocr_status: string | null;
  error: string | null;
  warnings: string[];
  proposed_filename: string | null;
  proposed_folder: string | null;
  custom_filename: boolean;
  final_filename: string | null;
  final_path: string | null;
  party_name: string | null;
  reference: string | null;
  doc_date: string | null;
  total_amount: string | null;
  currency: string | null;
  auto_approved: boolean;
  created_at: string;
  processed_at: string | null;
  approved_at: string | null;
  has_preview: boolean;
}

export interface DocumentDetail extends DocumentSummary {
  fields: Field[];
  pages: Page[];
  events: DocEvent[];
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface CategoryInfo {
  key: string;
  label: string;
  plural: string;
  description: string;
  file_prefix: string;
  folder_template: string;
  default_folder_template: string;
  fields: { key: string; label: string; kind: FieldKind }[];
}

export interface Stats {
  total: number;
  approved: number;
  needs_review: number;
  needs_review_low_confidence: number;
  failed: number;
  in_progress: number;
  rejected: number;
  by_category: { key: string; label: string; total: number; approved: number }[];
  recent_documents: DocumentSummary[];
  recent_events: DocEvent[];
}

export interface SessionInfo {
  csrf_token: string;
  token_required: boolean;
  version: string;
  max_file_mb: number;
  max_files_per_upload: number;
}

export interface SettingsView {
  providers: string[];
  ollama_model: string;
  claude_model: string;
  claude_configured: boolean;
  redact_pii: boolean;
  confidence_threshold: number;
  auto_approve: boolean;
  keep_originals: boolean;
  ocr_enabled: boolean;
  ocr_available: boolean;
  max_file_mb: number;
  max_pages: number;
  storage: { documents: string; inbox: string; database: string };
  categories: CategoryInfo[];
}

export interface UploadResult {
  file: string;
  ok: boolean;
  document_id?: number;
  duplicate?: boolean;
  existing_id?: number;
  error?: string;
}

export interface ReviewEdits {
  category?: string;
  fields?: Record<string, string | null>;
  filename?: string;
}
