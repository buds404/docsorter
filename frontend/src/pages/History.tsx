import { History } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { type Column, COLUMNS, DocumentTable } from "../components/DocumentTable";
import { Card, EmptyState, PageHeader, Pagination, Pill, Segmented } from "../components/ui";
import { formatDateTime, percent } from "../lib/format";
import { useDocuments, useEvents } from "../lib/queries";
import { OCR_LABEL } from "../lib/status";

const HISTORY_COLUMNS: Column[] = [
  {
    key: "files",
    label: "Original → final file name",
    sort: "original_name",
    render: (d) => (
      <div className="min-w-0">
        <div className="truncate font-medium" title={d.original_name}>
          {d.original_name}
        </div>
        <div className="truncate font-mono text-[11.5px] text-ink-3" title={d.final_path ?? ""}>
          {d.final_filename ? `→ ${d.final_filename}` : d.error ? <span className="font-sans text-bad">{d.error}</span> : "Not filed yet"}
        </div>
      </div>
    ),
  },
  COLUMNS.category!,
  {
    key: "result",
    label: "AI result",
    sort: "confidence",
    width: "150px",
    render: (d) =>
      d.confidence != null ? (
        <span className="text-[12px] text-ink-2">
          {percent(d.confidence)} · {d.provider?.split(":")[0] ?? "–"}
        </span>
      ) : (
        <span className="text-ink-4">–</span>
      ),
  },
  {
    key: "ocr",
    label: "Text",
    width: "120px",
    render: (d) =>
      d.ocr_status ? (
        <Pill tone={d.ocr_status === "low_quality" || d.ocr_status === "unavailable" ? "review" : "neutral"}>
          {OCR_LABEL[d.ocr_status] ?? d.ocr_status}
        </Pill>
      ) : (
        <span className="text-ink-4">–</span>
      ),
  },
  COLUMNS.uploaded!,
  {
    key: "processed",
    label: "Processed",
    sort: "processed_at",
    width: "130px",
    render: (d) => <span className="tabular text-[12px] text-ink-3">{formatDateTime(d.processed_at)}</span>,
  },
  COLUMNS.status!,
];

function DocumentsHistory() {
  const [sort, setSort] = useState("created_at");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const { data, isFetching } = useDocuments({ sort, order, page, page_size: 25 });
  return (
    <>
      <DocumentTable
        docs={data?.items ?? []}
        loading={isFetching && !data}
        columns={HISTORY_COLUMNS}
        sort={sort}
        order={order}
        onSort={(column) => {
          setOrder(sort === column && order === "desc" ? "asc" : "desc");
          setSort(column);
          setPage(1);
        }}
        empty={<EmptyState icon={<History className="size-5" />} title="No history yet" />}
      />
      {data && data.total > 0 && <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
    </>
  );
}

function ActivityLog() {
  const [page, setPage] = useState(1);
  const { data } = useEvents(page);
  if (data && !data.items.length) return <EmptyState icon={<History className="size-5" />} title="No activity yet" />;
  return (
    <>
      <ul className="divide-y divide-line/70 text-[13px]">
        {data?.items.map((event) => (
          <li key={event.id} className="grid grid-cols-[130px_minmax(0,220px)_minmax(0,1fr)] items-baseline gap-4 px-5 py-2.5">
            <span className="tabular text-[12px] text-ink-3">{formatDateTime(event.created_at)}</span>
            <Link to={`/documents/${event.document_id}`} className="truncate font-medium hover:text-brand-700">
              {event.document_name}
            </Link>
            <span className="truncate text-ink-2" title={event.message}>
              {event.message}
            </span>
          </li>
        ))}
      </ul>
      {data && <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
    </>
  );
}

export function HistoryPage() {
  const [view, setView] = useState<"documents" | "activity">("documents");
  return (
    <>
      <PageHeader
        title="Processing history"
        description="Every document with its outcome, and a log of every step: uploads, classifications, corrections, approvals and errors."
        actions={
          <Segmented
            value={view}
            onChange={setView}
            options={[
              { value: "documents", label: "Documents" },
              { value: "activity", label: "Activity log" },
            ]}
          />
        }
      />
      <Card>{view === "documents" ? <DocumentsHistory /> : <ActivityLog />}</Card>
    </>
  );
}
