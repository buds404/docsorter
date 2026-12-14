import { clsx } from "clsx";
import { ChevronLeft, ChevronRight, FileText, ImageOff, Maximize2, Minimize2, ScanText } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { fetchBlobUrl } from "../lib/api";
import type { DocumentDetail, Field } from "../lib/types";
import { Button, Pill, Segmented, Spinner } from "./ui";

/** Loads a protected page image as a blob URL (so the API token header can be sent). */
function usePageImage(docId: number, page: number, enabled: boolean) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let revoked = false;
    let current: string | null = null;
    setUrl(null);
    setError(false);
    fetchBlobUrl(`/api/documents/${docId}/preview/${page}`)
      .then((objectUrl) => {
        if (revoked) URL.revokeObjectURL(objectUrl);
        else {
          current = objectUrl;
          setUrl(objectUrl);
        }
      })
      .catch(() => !revoked && setError(true));
    return () => {
      revoked = true;
      if (current) URL.revokeObjectURL(current);
    };
  }, [docId, page, enabled]);
  return { url, error };
}

/** Splits text around the first occurrence of `needle` (whitespace-insensitive). */
export function highlight(text: string, needle: string | null | undefined): [string, string, string] | null {
  if (!needle || needle.trim().length < 2) return null;
  const words = needle.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const match = new RegExp(words.join("\\s+"), "i").exec(text);
  if (!match) return null;
  return [text.slice(0, match.index), match[0], text.slice(match.index + match[0].length)];
}

function TextView({ doc, active }: { doc: DocumentDetail; active: Field | null }) {
  const mark = useRef<HTMLElement>(null);
  useEffect(() => {
    mark.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [active?.key]);

  if (!doc.pages.length) {
    return <p className="p-6 text-[13px] text-ink-3">No text was extracted from this document.</p>;
  }
  return (
    <div className="space-y-4 p-4">
      {doc.pages.map((page) => {
        const parts = active && (active.page === page.number || active.page == null) ? highlight(page.text, active.source_text) : null;
        return (
          <section key={page.number} className="rounded-lg bg-surface shadow-card">
            <header className="flex items-center justify-between border-b border-line/70 px-4 py-2 text-[12px] text-ink-3">
              <span className="font-medium text-ink-2">Page {page.number}</span>
              {page.ocr && (
                <span className="inline-flex items-center gap-1">
                  <ScanText className="size-3.5" /> OCR
                  {page.ocr_confidence != null && ` · ${Math.round(page.ocr_confidence)}% read confidence`}
                </span>
              )}
            </header>
            <pre className="scrollbar-thin overflow-x-auto px-4 py-3 font-mono text-[12px] leading-[1.65] whitespace-pre-wrap text-ink-2">
              {parts ? (
                <>
                  {parts[0]}
                  <mark ref={mark}>{parts[1]}</mark>
                  {parts[2]}
                </>
              ) : (
                page.text || <span className="text-ink-4">(no text on this page)</span>
              )}
            </pre>
          </section>
        );
      })}
    </div>
  );
}

function PreviewView({ doc, page, setPage }: { doc: DocumentDetail; page: number; setPage: (p: number) => void }) {
  const [fit, setFit] = useState(true);
  const { url, error } = usePageImage(doc.id, page, doc.has_preview);
  const pages = doc.page_count ?? 1;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-line bg-canvas/80 px-3 py-1.5">
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">
            <ChevronLeft className="size-4" />
          </Button>
          <span className="tabular min-w-[64px] text-center text-[12px] text-ink-3">
            Page {page} of {pages}
          </span>
          <Button variant="ghost" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">
            <ChevronRight className="size-4" />
          </Button>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setFit(!fit)}
          icon={fit ? <Maximize2 className="size-3.5" /> : <Minimize2 className="size-3.5" />}
        >
          {fit ? "Actual size" : "Fit width"}
        </Button>
      </div>
      <div className="scrollbar-thin flex-1 overflow-auto bg-[#ecebe7] p-5">
        {error ? (
          <div className="flex h-full flex-col items-center justify-center text-center text-[13px] text-ink-3">
            <ImageOff className="mb-2 size-5" />
            The preview could not be loaded.
          </div>
        ) : !url ? (
          <div className="flex h-full items-center justify-center">
            <Spinner />
          </div>
        ) : (
          <img
            src={url}
            alt={`Page ${page} of ${doc.original_name}`}
            className={clsx("mx-auto rounded-sm bg-white shadow-pop", fit ? "w-full max-w-[860px]" : "max-w-none")}
          />
        )}
      </div>
    </div>
  );
}

export function DocumentViewer({ doc, active }: { doc: DocumentDetail; active: Field | null }) {
  const [tab, setTab] = useState<"preview" | "text">(doc.has_preview ? "preview" : "text");
  const [page, setPage] = useState(1);

  useEffect(() => {
    setTab(doc.has_preview ? "preview" : "text");
    setPage(1);
  }, [doc.id, doc.has_preview]);

  // Selecting a field jumps to the page it was found on.
  useEffect(() => {
    if (active?.page) setPage(active.page);
  }, [active?.key, active?.page]);

  const ocrPages = useMemo(() => doc.pages.filter((p) => p.ocr).length, [doc.pages]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2">
        <Segmented
          value={tab}
          onChange={setTab}
          options={[
            ...(doc.has_preview ? [{ value: "preview" as const, label: "Preview" }] : []),
            { value: "text" as const, label: "Extracted text" },
          ]}
        />
        <div className="flex items-center gap-2 text-[12px] text-ink-3">
          {ocrPages > 0 && <Pill>OCR on {ocrPages === doc.pages.length ? "all pages" : `${ocrPages} pages`}</Pill>}
          <FileText className="size-3.5" />
          {doc.page_count ?? 1} {doc.page_count === 1 ? "page" : "pages"}
        </div>
      </div>
      <div className={clsx("min-h-0 flex-1", tab === "text" && "scrollbar-thin overflow-auto bg-canvas")}>
        {tab === "preview" ? <PreviewView doc={doc} page={page} setPage={setPage} /> : <TextView doc={doc} active={active} />}
      </div>
    </div>
  );
}
