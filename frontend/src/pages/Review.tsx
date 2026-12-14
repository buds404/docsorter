import { clsx } from "clsx";
import { CheckCheck, ChevronLeft } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { DocumentViewer } from "../components/DocumentViewer";
import { ReviewForm } from "../components/ReviewForm";
import { Button, EmptyState, Kbd, Spinner } from "../components/ui";
import { CATEGORY_ICON } from "../lib/categories";
import { timeAgo } from "../lib/format";
import { useDocument, useDocuments } from "../lib/queries";
import type { DocumentDetail, DocumentSummary } from "../lib/types";

export function ReviewWorkspace({ doc, onDone }: { doc: DocumentDetail; onDone?: (doc: DocumentDetail) => void }) {
  const [activeKey, setActiveKey] = useState<string | null>(null);
  useEffect(() => setActiveKey(null), [doc.id]);
  const active = doc.fields.find((f) => f.key === activeKey) ?? null;
  return (
    <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_400px]">
      <div className="hidden min-h-0 border-r border-line lg:block">
        <DocumentViewer doc={doc} active={active} />
      </div>
      <div className="min-h-0 bg-surface">
        <ReviewForm doc={doc} activeKey={activeKey} onActivate={setActiveKey} onDone={onDone} />
      </div>
    </div>
  );
}

function QueueItem({ doc, active }: { doc: DocumentSummary; active: boolean }) {
  const Icon = CATEGORY_ICON[doc.category ?? "other"] ?? CATEGORY_ICON.other!;
  return (
    <Link
      to={`/review/${doc.id}`}
      className={clsx(
        "block border-l-2 px-4 py-3 transition-colors",
        active ? "border-brand-600 bg-surface" : "border-transparent hover:bg-black/[0.025]",
      )}
    >
      <div className="flex items-center gap-2">
        <Icon className="size-3.5 shrink-0 text-ink-3" strokeWidth={1.75} />
        <span className="truncate text-[13px] font-medium">{doc.party_name ?? doc.original_name}</span>
      </div>
      <div className="mt-0.5 flex items-center justify-between gap-2 pl-[22px] text-[12px] text-ink-3">
        <span className="truncate">{doc.category_label}</span>
        <span className="shrink-0">{timeAgo(doc.created_at)}</span>
      </div>
      {(doc.low_confidence || doc.status === "processing" || doc.status === "queued") && (
        <div className="mt-1 pl-[22px] text-[12px]">
          {doc.status === "needs_review" ? (
            <span className="text-review">{doc.uncertain_fields ? `${doc.uncertain_fields} to check` : "Low confidence"}</span>
          ) : (
            <span className="text-ink-4">Processing…</span>
          )}
        </div>
      )}
    </Link>
  );
}

export function ReviewPage() {
  const params = useParams();
  const navigate = useNavigate();
  // Oldest first: work through the queue in the order documents arrived.
  const queue = useDocuments({ status: ["needs_review", "queued", "processing"], sort: "created_at", order: "asc", page_size: 100 });
  const items = useMemo(() => queue.data?.items ?? [], [queue.data]);
  const reviewable = items.filter((d) => d.status === "needs_review");
  const selectedId = params.id ? Number(params.id) : reviewable[0]?.id;
  const { data: doc, isLoading } = useDocument(selectedId);

  // J / K move through the queue, like an email client.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || event.metaKey || event.ctrlKey) return;
      const index = items.findIndex((d) => d.id === selectedId);
      if (event.key === "j" && items[index + 1]) navigate(`/review/${items[index + 1]!.id}`);
      if (event.key === "k" && index > 0) navigate(`/review/${items[index - 1]!.id}`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items, selectedId, navigate]);

  const next = (done: DocumentDetail) => {
    const rest = reviewable.filter((d) => d.id !== done.id);
    const after = rest.find((d) => d.created_at >= done.created_at) ?? rest[0];
    navigate(after ? `/review/${after.id}` : "/review", { replace: true });
  };

  if (queue.isLoading) {
    return (
      <div className="flex h-[calc(100vh-56px)] items-center justify-center">
        <Spinner />
      </div>
    );
  }

  if (!items.length && !params.id) {
    return (
      <div className="mx-auto max-w-[1240px] px-4 py-7 lg:px-8">
        <EmptyState
          icon={<CheckCheck className="size-5" />}
          title="Nothing to review"
          action={
            <Button variant="primary" onClick={() => navigate("/upload")}>
              Upload documents
            </Button>
          }
        >
          Every document has been reviewed. New uploads appear here as soon as they are read.
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="flex h-[calc(100vh-56px)] min-h-0">
      <aside className="hidden w-[272px] shrink-0 flex-col border-r border-line bg-canvas xl:flex">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <div>
            <h1 className="text-[14px] font-semibold">Review queue</h1>
            <p className="text-[12px] text-ink-3">{reviewable.length} waiting</p>
          </div>
          <span className="flex items-center gap-1 text-[11px] text-ink-4">
            <Kbd>J</Kbd>
            <Kbd>K</Kbd>
          </span>
        </div>
        <nav className="scrollbar-thin flex-1 overflow-y-auto py-1">
          {items.map((item) => (
            <QueueItem key={item.id} doc={item} active={item.id === selectedId} />
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-line px-4 py-2 xl:hidden">
          <Link to="/" className="inline-flex items-center gap-1 text-[13px] text-ink-3 hover:text-ink">
            <ChevronLeft className="size-4" /> Back
          </Link>
          <span className="ml-auto text-[12px] text-ink-3">{reviewable.length} waiting</span>
        </div>
        {doc ? (
          <ReviewWorkspace doc={doc} onDone={next} />
        ) : isLoading ? (
          <div className="flex flex-1 items-center justify-center">
            <Spinner />
          </div>
        ) : (
          <EmptyState icon={<CheckCheck className="size-5" />} title="All done">
            Pick a document on the left, or upload more.
          </EmptyState>
        )}
      </div>
    </div>
  );
}
