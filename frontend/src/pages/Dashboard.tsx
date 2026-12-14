import { clsx } from "clsx";
import { AlertTriangle, ArrowRight, CheckCircle2, FileStack, ListChecks, Upload } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { DocumentName } from "../components/DocumentRow";
import { Button, Card, CardHeader, EmptyState, PageHeader, Skeleton, StatusBadge } from "../components/ui";
import { CATEGORY_ICON, CategoryLabel } from "../lib/categories";
import { plural, timeAgo } from "../lib/format";
import { useStats } from "../lib/queries";
import type { DocEvent, Stats } from "../lib/types";

function Metric({
  label,
  value,
  hint,
  to,
  tone,
}: {
  label: string;
  value: number;
  hint: ReactNode;
  to: string;
  tone?: "review" | "bad";
}) {
  return (
    <Link
      to={to}
      className="group rounded-xl bg-surface px-5 py-4 shadow-card transition-shadow hover:shadow-[0_1px_2px_rgb(28_27_25/0.06),0_0_0_1px_var(--color-line-strong)]"
    >
      <div className="text-[13px] text-ink-3">{label}</div>
      <div
        className={clsx(
          "tabular mt-1 text-[28px] leading-8 font-semibold tracking-[-0.02em]",
          tone === "review" && value > 0 && "text-review",
          tone === "bad" && value > 0 && "text-bad",
        )}
      >
        {value.toLocaleString()}
      </div>
      <div className="mt-1 flex items-center justify-between text-[12px] text-ink-3">
        <span>{hint}</span>
        <ArrowRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
      </div>
    </Link>
  );
}

function ReviewBanner({ stats }: { stats: Stats }) {
  const navigate = useNavigate();
  if (!stats.needs_review) return null;
  const low = stats.needs_review_low_confidence;
  return (
    <div className="mb-6 flex flex-wrap items-center gap-4 rounded-xl border border-review-line bg-review-bg/60 px-5 py-3.5">
      <div className="flex size-8 items-center justify-center rounded-lg bg-surface text-review shadow-card">
        <ListChecks className="size-4" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="font-medium">{plural(stats.needs_review, "document")} waiting for your review</div>
        <div className="text-[13px] text-ink-3">
          {low
            ? `${plural(low, "has", "have")} values the system was unsure about. Nothing is filed until you approve it.`
            : "Nothing is renamed or filed until you approve it."}
        </div>
      </div>
      <Button variant="primary" onClick={() => navigate("/review")}>
        Start reviewing
      </Button>
    </div>
  );
}

function CategoryBreakdown({ stats }: { stats: Stats }) {
  const max = Math.max(1, ...stats.by_category.map((c) => c.total));
  return (
    <ul className="space-y-3 px-5 py-4">
      {stats.by_category.map((c) => {
        const Icon = CATEGORY_ICON[c.key] ?? FileStack;
        return (
          <li key={c.key}>
            <Link to={`/documents?category=${c.key}`} className="group block">
              <div className="flex items-center justify-between text-[13px]">
                <span className="inline-flex items-center gap-2 text-ink-2 group-hover:text-ink">
                  <Icon className="size-3.5 text-ink-3" strokeWidth={1.75} />
                  {c.label}
                </span>
                <span className="tabular text-ink-3">
                  <span className="font-medium text-ink">{c.total}</span>
                  {c.total > 0 && <span className="text-ink-4"> · {c.approved} filed</span>}
                </span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-black/[0.05]">
                <div className="flex h-full" style={{ width: `${(c.total / max) * 100}%` }}>
                  <div className="h-full bg-brand-600" style={{ width: `${c.total ? (c.approved / c.total) * 100 : 0}%` }} />
                  <div className="h-full flex-1 bg-brand-200" />
                </div>
              </div>
            </Link>
          </li>
        );
      })}
      <li className="flex items-center gap-4 pt-1 text-[12px] text-ink-3">
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-brand-600" /> Filed
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-brand-200" /> In review or processing
        </span>
      </li>
    </ul>
  );
}

const EVENT_DOT: Record<string, string> = {
  approved: "bg-ok",
  failed: "bg-bad",
  rejected: "bg-ink-4",
  edited: "bg-brand-500",
  classified: "bg-ink-3",
};

export function ActivityList({ events }: { events: DocEvent[] }) {
  if (!events.length) return <p className="px-5 py-6 text-[13px] text-ink-3">No activity yet.</p>;
  return (
    <ol className="px-5 py-3">
      {events.map((event, index) => (
        <li key={event.id} className="relative flex gap-3 pb-3 last:pb-0">
          {index < events.length - 1 && <span className="absolute top-3 bottom-0 left-[3px] w-px bg-line" />}
          <span className={clsx("relative mt-1.5 size-[7px] shrink-0 rounded-full", EVENT_DOT[event.kind] ?? "bg-ink-4")} />
          <div className="min-w-0 text-[13px]">
            <Link to={`/documents/${event.document_id}`} className="block truncate font-medium hover:text-brand-700">
              {event.document_name}
            </Link>
            <div className="truncate text-ink-3" title={event.message}>
              {event.message}
            </div>
            <div className="text-[12px] text-ink-4">{timeAgo(event.created_at)}</div>
          </div>
        </li>
      ))}
    </ol>
  );
}

export function DashboardPage() {
  const { data: stats, isLoading } = useStats();
  const navigate = useNavigate();

  if (isLoading || !stats) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-[108px] rounded-xl" />
          ))}
        </div>
      </>
    );
  }

  if (stats.total === 0) {
    return (
      <>
        <PageHeader title="Dashboard" />
        <Card>
          <EmptyState
            icon={<Upload className="size-5" />}
            title="No documents yet"
            action={
              <Button variant="primary" onClick={() => navigate("/upload")}>
                Upload documents
              </Button>
            }
          >
            Upload invoices, receipts, bank statements, purchase orders or expense reports. DocuFlow
            reads them, suggests a name and a folder, and waits for your approval.
          </EmptyState>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="What came in, what is waiting for you, and what has been filed."
      />
      <ReviewBanner stats={stats} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Metric label="Total documents" value={stats.total} to="/documents" hint={stats.in_progress ? `${stats.in_progress} processing now` : "All uploads"} />
        <Metric label="Filed" value={stats.approved} to="/documents?status=approved" hint="Renamed and organized" />
        <Metric label="Awaiting review" value={stats.needs_review} to="/review" tone="review" hint={stats.needs_review_low_confidence ? `${stats.needs_review_low_confidence} low confidence` : "Ready to approve"} />
        <Metric label="Failed" value={stats.failed} to="/documents?status=failed" tone="bad" hint={stats.failed ? "Could not be read" : "No problems"} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_340px]">
        <Card>
          <CardHeader
            title="Recent uploads"
            action={
              <Link to="/documents" className="text-[13px] font-medium text-brand-700 hover:text-brand-800">
                View all
              </Link>
            }
          />
          <ul className="divide-y divide-line/70">
            {stats.recent_documents.map((doc) => (
              <li key={doc.id}>
                <Link
                  to={doc.status === "needs_review" ? `/review/${doc.id}` : `/documents/${doc.id}`}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-4 px-5 py-3 hover:bg-subtle sm:grid-cols-[minmax(0,1fr)_150px_110px_90px]"
                >
                  <DocumentName doc={doc} />
                  <span className="hidden text-[13px] sm:block">
                    <CategoryLabel category={doc.category} label={doc.category_label} />
                  </span>
                  <span>
                    <StatusBadge status={doc.status} />
                  </span>
                  <span className="hidden text-right text-[12px] text-ink-3 sm:block">{timeAgo(doc.created_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Documents by category" />
            <CategoryBreakdown stats={stats} />
          </Card>
          <Card>
            <CardHeader title="Recent activity" />
            <ActivityList events={stats.recent_events} />
          </Card>
        </div>
      </div>

      {stats.failed > 0 && (
        <p className="mt-6 flex items-center gap-2 text-[13px] text-ink-3">
          <AlertTriangle className="size-4 text-bad" />
          {plural(stats.failed, "document")} could not be read.
          <Link to="/documents?status=failed" className="font-medium text-brand-700">
            See why
          </Link>
        </p>
      )}
      {stats.total > 0 && stats.needs_review === 0 && stats.in_progress === 0 && (
        <p className="mt-6 flex items-center gap-2 text-[13px] text-ink-3">
          <CheckCircle2 className="size-4 text-ok" /> You are all caught up.
        </p>
      )}
    </>
  );
}
