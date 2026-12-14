import { clsx } from "clsx";
import { AlertCircle, CheckCircle2, Copy, FileUp, LoaderCircle, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { Button, Card, CardHeader, PageHeader, StatusBadge } from "../components/ui";
import { CategoryLabel } from "../lib/categories";
import { formatBytes } from "../lib/format";
import { useDocument } from "../lib/queries";
import { useSession } from "../lib/session";
import { ACCEPTED_TYPES } from "../lib/status";
import { addFiles, clearFinished, type UploadItem, useUploads } from "../lib/uploads";

function Dropzone() {
  const session = useSession();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (e.dataTransfer.files.length) addFiles(e.dataTransfer.files, session.max_file_mb);
      }}
      className={clsx(
        "relative flex flex-col items-center justify-center rounded-xl border-[1.5px] border-dashed px-6 py-14 text-center transition-colors",
        over ? "border-brand-500 bg-brand-50" : "border-line-strong bg-surface",
      )}
    >
      <div
        className={clsx(
          "mb-4 flex size-11 items-center justify-center rounded-xl shadow-card",
          over ? "bg-brand-700 text-white" : "bg-surface text-brand-700",
        )}
      >
        <FileUp className="size-5" strokeWidth={1.75} />
      </div>
      <p className="text-[15px] font-medium">Drop documents here</p>
      <p className="mt-1 text-[13px] text-ink-3">
        or{" "}
        <button type="button" className="font-medium text-brand-700 underline-offset-2 hover:underline" onClick={() => input.current?.click()}>
          browse your computer
        </button>
      </p>
      <p className="mt-4 text-[12px] text-ink-4">
        PDF, PNG, JPG, TIFF, DOCX or TXT · up to {session.max_file_mb} MB each
      </p>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPTED_TYPES}
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.length) addFiles(e.target.files, session.max_file_mb);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function UploadRow({ item }: { item: UploadItem }) {
  const processing = item.state === "uploaded";
  const { data: doc } = useDocument(processing ? item.documentId : undefined);

  let right: ReactNode;
  if (item.state === "waiting") right = <span className="text-[12px] text-ink-4">Waiting</span>;
  else if (item.state === "uploading")
    right = <span className="tabular text-[12px] text-ink-3">{Math.round(item.progress * 100)}%</span>;
  else if (item.state === "error")
    right = <span className="text-[12px] font-medium text-bad">Not uploaded</span>;
  else if (item.state === "duplicate")
    right = (
      <Link to={`/documents/${item.documentId}`} className="text-[12px] font-medium text-brand-700">
        View existing
      </Link>
    );
  else if (doc) right = <StatusBadge status={doc.status} />;
  else right = <LoaderCircle className="size-4 animate-spin text-ink-4" />;

  const icon =
    item.state === "error" ? (
      <AlertCircle className="size-4 text-bad" />
    ) : item.state === "duplicate" ? (
      <Copy className="size-4 text-ink-3" />
    ) : doc && doc.status !== "queued" && doc.status !== "processing" ? (
      <CheckCircle2 className={clsx("size-4", doc.status === "failed" ? "text-bad" : "text-ok")} />
    ) : (
      <LoaderCircle className="size-4 animate-spin text-brand-600" />
    );

  const detail =
    item.message ??
    (doc?.status === "failed"
      ? doc.error
      : doc?.category
        ? null
        : `${formatBytes(item.size)}${item.state === "uploaded" ? " · reading and classifying…" : ""}`);

  return (
    <li className="px-5 py-3">
      <div className="flex items-center gap-3">
        {icon}
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium" title={item.name}>
            {item.name}
          </div>
          <div className="mt-0.5 flex items-center gap-2 text-[12px] text-ink-3">
            {doc?.category && doc.status !== "failed" && (
              <>
                <CategoryLabel category={doc.category} label={doc.category_label} />
                {doc.proposed_filename && (
                  <span className="truncate font-mono text-[11.5px] text-ink-3">→ {doc.proposed_filename}</span>
                )}
              </>
            )}
            {detail && <span className={clsx("truncate", item.state === "error" && "text-bad")}>{detail}</span>}
          </div>
        </div>
        {right}
      </div>
      {item.state === "uploading" && (
        <div className="mt-2 ml-7 h-1 overflow-hidden rounded-full bg-black/[0.06]">
          <div className="h-full rounded-full bg-brand-600 transition-[width]" style={{ width: `${item.progress * 100}%` }} />
        </div>
      )}
    </li>
  );
}

export function UploadPage() {
  const uploads = useUploads();
  const navigate = useNavigate();
  const sending = uploads.filter((u) => u.state === "waiting" || u.state === "uploading").length;
  const problems = uploads.filter((u) => u.state === "error" || u.state === "duplicate").length;
  const uploaded = uploads.filter((u) => u.state === "uploaded").length;

  return (
    <>
      <PageHeader
        title="Upload documents"
        description="Add one file or a whole batch. Each file is checked, read and classified on its own, so one bad file never holds up the rest."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <Dropzone />
          {uploads.length > 0 && (
            <Card className="animate-fade-in">
              <CardHeader
                title="This batch"
                description={
                  sending
                    ? `Uploading ${sending} of ${uploads.length}…`
                    : `${uploaded} uploaded${problems ? ` · ${problems} need attention` : ""}`
                }
                action={
                  <div className="flex gap-2">
                    <Button variant="ghost" size="sm" disabled={sending > 0} onClick={clearFinished}>
                      Clear
                    </Button>
                    <Button variant="primary" size="sm" disabled={!uploaded} onClick={() => navigate("/review")}>
                      Review now
                    </Button>
                  </div>
                }
              />
              <ul className="divide-y divide-line/70">
                {uploads.map((item) => (
                  <UploadRow key={item.id} item={item} />
                ))}
              </ul>
            </Card>
          )}
        </div>

        <aside className="space-y-4 text-[13px]">
          <Card className="p-5">
            <h2 className="font-semibold">What happens next</h2>
            <ol className="mt-3 space-y-3 text-ink-2">
              {[
                ["Checked", "File type, size and integrity are verified, and duplicates are caught."],
                ["Read", "Text is extracted page by page. Scans and photos are cleaned up and read with OCR."],
                ["Classified", "The document type and key details are extracted, with the page each value came from."],
                ["Reviewed by you", "You confirm or correct the details and the file name."],
                ["Filed", "Only then is the file renamed and moved into its folder."],
              ].map(([title, text], index) => (
                <li key={title} className="flex gap-3">
                  <span className="tabular flex size-5 shrink-0 items-center justify-center rounded-full bg-canvas text-[11px] font-semibold text-ink-3 ring-1 ring-line">
                    {index + 1}
                  </span>
                  <span>
                    <span className="font-medium text-ink">{title}.</span> {text}
                  </span>
                </li>
              ))}
            </ol>
          </Card>
          <div className="flex gap-2.5 rounded-xl border border-line px-4 py-3 text-ink-3">
            <ShieldCheck className="mt-0.5 size-4 shrink-0 text-ok" />
            <p>Your original files are never changed. Use synthetic or sample documents when you demo the app.</p>
          </div>
        </aside>
      </div>
    </>
  );
}
