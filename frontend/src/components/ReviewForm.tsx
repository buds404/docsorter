import { clsx } from "clsx";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FolderOpen,
  Info,
  PencilLine,
  RotateCcw,
  Undo2,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";

import { ApiError, fetchBlobUrl } from "../lib/api";
import { formatDate, formatDateTime, formatMoney, percent } from "../lib/format";
import { useCategories, useReviewActions } from "../lib/queries";
import { OCR_LABEL } from "../lib/status";
import type { DocumentDetail, Field, ReviewEdits } from "../lib/types";
import { Button, Confidence, Input, Pill, Select, StatusBadge } from "./ui";

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
export const APPROVE_SHORTCUT = isMac ? "⌘↵" : "Ctrl ↵";

function FieldStatus({ field, onShow }: { field: Field; onShow: () => void }) {
  if (field.edited) return <Pill tone="brand">Edited</Pill>;
  if (!field.found) return <span className="text-[12px] text-ink-4">Not found</span>;
  if (field.uncertain)
    return (
      <Pill tone="review" className="cursor-help">
        <span title={field.note ?? "Please check this value"} className="inline-flex items-center gap-1">
          <AlertTriangle className="size-3" /> Check
        </span>
      </Pill>
    );
  if (field.page)
    return (
      <button
        type="button"
        onClick={onShow}
        className="rounded px-1 text-[12px] text-ink-3 underline decoration-line-strong underline-offset-2 hover:text-brand-700 hover:decoration-brand-300"
        title="Show where this was found"
      >
        p.{field.page}
      </button>
    );
  return null;
}

/** A native date picker for dates, unless the value is not a clean date yet. */
function inputType(field: Field, value: string) {
  return field.kind === "date" && (!value || /^\d{4}-\d{2}-\d{2}$/.test(value)) ? "date" : "text";
}

interface Props {
  doc: DocumentDetail;
  activeKey: string | null;
  onActivate: (key: string | null) => void;
  onDone?: (doc: DocumentDetail) => void;
}

export function ReviewForm({ doc, activeKey, onActivate, onDone }: Props) {
  const categories = useCategories();
  const actions = useReviewActions(doc.id);
  const editable = doc.status === "needs_review";

  const [values, setValues] = useState<Record<string, string>>({});
  const [filename, setFilename] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  // Reset the form whenever another document (or a new version of it) is shown.
  useEffect(() => {
    setValues(Object.fromEntries(doc.fields.map((f) => [f.key, f.value ?? ""])));
    setFilename(doc.proposed_filename ?? "");
    setErrors({});
    setFormError(null);
    setRejecting(false);
    setReason("");
  }, [doc.id, doc.fields, doc.proposed_filename, doc.custom_filename]);

  const changedFields = useMemo(() => {
    const changed: Record<string, string | null> = {};
    for (const field of doc.fields) {
      const value = values[field.key] ?? "";
      if (value !== (field.value ?? "")) changed[field.key] = value || null;
    }
    return changed;
  }, [values, doc.fields]);

  // The input starts with the proposed name. Clearing it means "use the standard name".
  const filenameChanged = filename.trim() !== (doc.proposed_filename ?? "");
  const dirty = Object.keys(changedFields).length > 0 || filenameChanged;

  function edits(extra: ReviewEdits = {}): ReviewEdits {
    const body: ReviewEdits = { ...extra };
    if (Object.keys(changedFields).length) body.fields = changedFields;
    if (filenameChanged) body.filename = filename.trim();
    return body;
  }

  function handleError(error: unknown) {
    if (error instanceof ApiError) {
      setErrors(error.errors);
      setFormError(Object.keys(error.errors).length ? "Please fix the highlighted values." : error.message);
    } else setFormError("Something went wrong. Please try again.");
  }

  const approve = () => {
    setErrors({});
    actions.approve.mutate(edits(), { onSuccess: (d) => onDone?.(d), onError: handleError });
  };
  const save = () => {
    setErrors({});
    actions.save.mutate(edits(), { onError: handleError });
  };
  const changeCategory = (category: string) => {
    // Keep edits to fields that the new category also has.
    const keys = new Set(categories.data?.find((c) => c.key === category)?.fields.map((f) => f.key));
    const kept = Object.fromEntries(Object.entries(changedFields).filter(([k]) => keys.has(k)));
    actions.save.mutate(
      { category, ...(Object.keys(kept).length ? { fields: kept } : {}) },
      { onError: handleError },
    );
  };

  // Keyboard: Ctrl/Cmd + Enter approves.
  useEffect(() => {
    if (!editable) return;
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
        event.preventDefault();
        approve();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const busy = actions.approve.isPending || actions.save.isPending || actions.reject.isPending;
  const folder = doc.status === "approved" ? doc.final_path?.split("/").slice(0, -1).join("/") : doc.proposed_folder;
  const shownName = doc.status === "approved" ? doc.final_filename : filename || doc.proposed_filename;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
        {/* Header */}
        <div className="border-b border-line px-5 pt-4 pb-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h2 className="truncate text-[15px] font-semibold" title={doc.original_name}>
                {doc.original_name}
              </h2>
              <p className="mt-0.5 text-[12px] text-ink-3">
                Uploaded {formatDateTime(doc.created_at)}
                {doc.source !== "upload" && ` · from ${doc.source === "watcher" ? "inbox folder" : doc.source}`}
              </p>
            </div>
            <StatusBadge status={doc.status} />
          </div>
          {doc.status !== "queued" && doc.status !== "processing" && doc.category && (
            <dl className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[12px] text-ink-3">
              <div className="flex items-center gap-1.5">
                <dt>Confidence</dt>
                <dd>
                  <Confidence value={doc.confidence} />
                </dd>
              </div>
              {doc.ocr_status && (
                <div className="flex gap-1.5">
                  <dt>Text</dt>
                  <dd className="text-ink-2">{OCR_LABEL[doc.ocr_status] ?? doc.ocr_status}</dd>
                </div>
              )}
              {doc.provider && (
                <div className="flex gap-1.5">
                  <dt>Read by</dt>
                  <dd className="text-ink-2">{providerLabel(doc.provider)}</dd>
                </div>
              )}
            </dl>
          )}
        </div>

        {/* Problems and notices */}
        {(doc.error || doc.warnings.length > 0 || (editable && doc.low_confidence)) && (
          <div className="space-y-2 px-5 pt-4">
            {doc.error && (
              <Notice tone="bad" icon={<XCircle className="size-4" />}>
                {doc.error}
              </Notice>
            )}
            {editable && doc.low_confidence && (
              <Notice tone="review" icon={<AlertTriangle className="size-4" />}>
                {doc.uncertain_fields
                  ? `${doc.uncertain_fields} ${doc.uncertain_fields === 1 ? "value needs" : "values need"} a check before filing.`
                  : `The document type was recognized with ${percent(doc.confidence)} confidence. Please confirm it.`}
              </Notice>
            )}
            {doc.warnings.map((warning) => (
              <Notice key={warning} tone="neutral" icon={<Info className="size-4" />}>
                {warning}
              </Notice>
            ))}
          </div>
        )}

        {doc.status === "queued" || doc.status === "processing" ? (
          <div className="px-5 py-10 text-center text-[13px] text-ink-3">Reading and classifying this document…</div>
        ) : doc.status === "failed" ? null : (
          <>
            {/* Category */}
            <div className="px-5 pt-5">
              <label className="mb-1.5 block text-[12px] font-medium text-ink-3" htmlFor="category">
                Document type
              </label>
              <Select
                id="category"
                className="w-full"
                value={doc.category ?? "other"}
                disabled={!editable || busy}
                onChange={(e) => changeCategory(e.target.value)}
              >
                {categories.data?.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </div>

            {/* Fields */}
            <div className="px-5 pt-5">
              <h3 className="mb-2 text-[12px] font-medium text-ink-3">Extracted details</h3>
              <ul className="divide-y divide-line/70 rounded-lg ring-1 ring-line">
                {doc.fields.map((field) => {
                  const active = activeKey === field.key;
                  return (
                    <li
                      key={field.key}
                      className={clsx(
                        "px-3 py-2.5 transition-colors first:rounded-t-lg last:rounded-b-lg",
                        active ? "bg-brand-50/60" : field.uncertain && !field.edited ? "bg-review-bg/40" : "",
                      )}
                    >
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <label htmlFor={`f-${field.key}`} className="text-[12px] font-medium text-ink-2">
                          {field.label}
                        </label>
                        <FieldStatus field={field} onShow={() => onActivate(field.key)} />
                      </div>
                      {editable ? (
                        <Input
                          id={`f-${field.key}`}
                          type={inputType(field, values[field.key] ?? "")}
                          value={values[field.key] ?? ""}
                          placeholder={field.found ? "" : "Not in the document"}
                          invalid={Boolean(errors[field.key])}
                          className={clsx(field.kind === "money" && "tabular", field.kind === "currency" && "uppercase")}
                          maxLength={field.kind === "currency" ? 3 : 200}
                          onFocus={() => onActivate(field.key)}
                          onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
                        />
                      ) : (
                        <div className="text-[13px]">{displayValue(field, doc.currency) || <span className="text-ink-4">—</span>}</div>
                      )}
                      {errors[field.key] && <p className="mt-1 text-[12px] text-bad">{errors[field.key]}</p>}
                      {field.source_text && !errors[field.key] && (
                        <button
                          type="button"
                          onClick={() => onActivate(field.key)}
                          className="mt-1 block max-w-full truncate text-left font-mono text-[11px] text-ink-4 hover:text-ink-3"
                          title="Show in document"
                        >
                          “{field.source_text}”
                        </button>
                      )}
                      {field.uncertain && field.note && !field.edited && (
                        <p className="mt-1 text-[12px] text-review">{field.note}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>

            {/* Filing */}
            <div className="px-5 pt-5 pb-6">
              <h3 className="mb-2 text-[12px] font-medium text-ink-3">
                {doc.status === "approved" ? "Filed as" : "Will be filed as"}
              </h3>
              <div className="rounded-lg bg-subtle p-3 ring-1 ring-line">
                <div className="flex items-center gap-1.5 text-[12px] text-ink-3">
                  <FolderOpen className="size-3.5" />
                  <span className="truncate">Documents / {folder?.split("/").join(" / ")}</span>
                </div>
                {editable ? (
                  <>
                    <Input
                      className="mt-2 font-mono text-[12px]"
                      value={filename}
                      placeholder="Standard name"
                      invalid={Boolean(errors.filename)}
                      onChange={(e) => setFilename(e.target.value)}
                      aria-label="File name"
                    />
                    {errors.filename ? (
                      <p className="mt-1 text-[12px] text-bad">{errors.filename}</p>
                    ) : (
                      <p className="mt-1.5 flex items-center gap-1 text-[12px] text-ink-4">
                        <PencilLine className="size-3" />
                        {doc.custom_filename ? (
                          <>
                            Custom name.
                            <button
                              type="button"
                              className="font-medium text-brand-700 hover:underline"
                              disabled={busy}
                              onClick={() => actions.save.mutate({ filename: "" }, { onError: handleError })}
                            >
                              Use the standard name
                            </button>
                          </>
                        ) : (
                          "Standard name. Edit it if you like; the extension always matches the file."
                        )}
                      </p>
                    )}
                  </>
                ) : (
                  <div className="mt-1.5 font-mono text-[12px] break-all text-ink">{shownName}</div>
                )}
              </div>
              {doc.status === "approved" && (
                <p className="mt-2 flex items-center gap-1.5 text-[12px] text-ink-3">
                  <CheckCircle2 className="size-3.5 text-ok" />
                  {doc.auto_approved ? "Filed automatically" : "Approved"} {formatDateTime(doc.approved_at)}
                </p>
              )}
            </div>
          </>
        )}
      </div>

      {/* Actions */}
      <div className="border-t border-line bg-surface px-5 py-3">
        {formError && <p className="mb-2 text-[12px] text-bad">{formError}</p>}
        {rejecting ? (
          <div className="flex items-center gap-2">
            <Input autoFocus placeholder="Reason (optional)" value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} />
            <Button variant="ghost" onClick={() => setRejecting(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={actions.reject.isPending}
              onClick={() => actions.reject.mutate(reason, { onSuccess: (d) => onDone?.(d), onError: handleError })}
            >
              Reject
            </Button>
          </div>
        ) : editable ? (
          <div className="flex items-center gap-2">
            <Button variant="ghost" className="text-bad hover:text-bad" onClick={() => setRejecting(true)} disabled={busy}>
              Reject
            </Button>
            <div className="ml-auto flex items-center gap-2">
              {dirty && (
                <Button variant="ghost" icon={<Undo2 className="size-3.5" />} onClick={() => {
                  setValues(Object.fromEntries(doc.fields.map((f) => [f.key, f.value ?? ""])));
                  setFilename(doc.proposed_filename ?? "");
                  setErrors({});
                }}>
                  Undo
                </Button>
              )}
              <Button onClick={save} disabled={!dirty || busy} loading={actions.save.isPending}>
                Save
              </Button>
              <Button variant="primary" onClick={approve} loading={actions.approve.isPending} disabled={busy} shortcut={APPROVE_SHORTCUT}>
                Approve and file
              </Button>
            </div>
          </div>
        ) : doc.status === "failed" ? (
          <div className="flex items-center gap-2">
            <Button variant="ghost" className="text-bad hover:text-bad" onClick={() => setRejecting(true)}>
              Reject
            </Button>
            <Button
              className="ml-auto"
              variant="primary"
              icon={<RotateCcw className="size-3.5" />}
              loading={actions.retry.isPending}
              onClick={() => actions.retry.mutate(undefined, { onError: handleError })}
            >
              Try again
            </Button>
          </div>
        ) : doc.status === "approved" ? (
          <DownloadButton doc={doc} />
        ) : (
          <p className="text-[12px] text-ink-3">
            {doc.status === "rejected" ? "This document was rejected. Upload it again to process it." : "Processing…"}
          </p>
        )}
      </div>
    </div>
  );
}

function DownloadButton({ doc }: { doc: DocumentDetail }) {
  const [busy, setBusy] = useState(false);
  return (
    <Button
      icon={<Download className="size-3.5" />}
      loading={busy}
      onClick={async () => {
        setBusy(true);
        try {
          const url = await fetchBlobUrl(`/api/documents/${doc.id}/file`);
          const link = document.createElement("a");
          link.href = url;
          link.download = doc.final_filename ?? doc.original_name;
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 10_000);
        } finally {
          setBusy(false);
        }
      }}
    >
      Download file
    </Button>
  );
}

function Notice({ tone, icon, children }: { tone: "bad" | "review" | "neutral"; icon: ReactNode; children: ReactNode }) {
  return (
    <div
      className={clsx(
        "flex gap-2 rounded-lg px-3 py-2 text-[12.5px]",
        tone === "bad" && "bg-bad-bg text-bad",
        tone === "review" && "bg-review-bg text-review",
        tone === "neutral" && "bg-canvas text-ink-2",
      )}
    >
      <span className="mt-px shrink-0">{icon}</span>
      <span>{children}</span>
    </div>
  );
}

function displayValue(field: Field, currency: string | null) {
  if (!field.value) return "";
  if (field.kind === "date") return formatDate(field.value);
  if (field.kind === "money") return formatMoney(field.value, currency);
  return field.value;
}

function providerLabel(provider: string) {
  if (provider.startsWith("ollama")) return `Local AI (${provider.split(":").slice(1).join(":")})`;
  if (provider.startsWith("claude")) return "Claude API";
  if (provider === "rules") return "Rules (offline)";
  if (provider === "reviewer") return "Reviewer";
  return provider;
}
