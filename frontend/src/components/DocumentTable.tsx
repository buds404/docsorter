import { clsx } from "clsx";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import type { ReactNode } from "react";
import { useNavigate } from "react-router";

import { CategoryLabel } from "../lib/categories";
import { formatDate, formatDateTime, formatMoney } from "../lib/format";
import type { DocumentSummary } from "../lib/types";
import { DocumentName } from "./DocumentRow";
import { Confidence, Skeleton, StatusBadge } from "./ui";

export interface Column {
  key: string;
  label: string;
  sort?: string;
  align?: "right";
  width?: string;
  render: (doc: DocumentSummary) => ReactNode;
}

export const COLUMNS: Record<string, Column> = {
  document: { key: "document", label: "Document", sort: "original_name", render: (d) => <DocumentName doc={d} /> },
  final: { key: "final", label: "File", sort: "original_name", render: (d) => <DocumentName doc={d} showFinal /> },
  category: {
    key: "category",
    label: "Type",
    sort: "category",
    width: "150px",
    render: (d) => <CategoryLabel category={d.category} label={d.category_label} />,
  },
  date: {
    key: "date",
    label: "Document date",
    sort: "doc_date",
    width: "130px",
    render: (d) => <span className="tabular text-ink-2">{formatDate(d.doc_date)}</span>,
  },
  amount: {
    key: "amount",
    label: "Amount",
    sort: "total_amount",
    align: "right",
    width: "130px",
    render: (d) => <span className="tabular font-medium">{formatMoney(d.total_amount, d.currency)}</span>,
  },
  confidence: {
    key: "confidence",
    label: "Confidence",
    sort: "confidence",
    width: "120px",
    render: (d) => <Confidence value={d.confidence} />,
  },
  status: { key: "status", label: "Status", sort: "status", width: "120px", render: (d) => <StatusBadge status={d.status} /> },
  uploaded: {
    key: "uploaded",
    label: "Uploaded",
    sort: "created_at",
    width: "130px",
    render: (d) => <span className="tabular text-[12px] text-ink-3">{formatDateTime(d.created_at)}</span>,
  },
};

export function DocumentTable({
  docs,
  columns,
  sort,
  order,
  onSort,
  loading,
  empty,
}: {
  docs: DocumentSummary[];
  columns: Column[];
  sort: string;
  order: "asc" | "desc";
  onSort: (sort: string) => void;
  loading?: boolean;
  empty: ReactNode;
}) {
  const navigate = useNavigate();
  const template = columns.map((c) => c.width ?? "minmax(0,1fr)").join(" ");

  return (
    <div className="scrollbar-thin overflow-x-auto">
      <div role="table" className="min-w-[860px] text-[13px]">
        <div role="row" className="grid items-center gap-4 border-b border-line bg-subtle px-5 py-2" style={{ gridTemplateColumns: template }}>
          {columns.map((column) => (
            <div key={column.key} role="columnheader" className={clsx(column.align === "right" && "text-right")}>
              {column.sort ? (
                <button
                  type="button"
                  onClick={() => onSort(column.sort!)}
                  className={clsx(
                    "inline-flex items-center gap-1 text-[12px] font-medium hover:text-ink",
                    sort === column.sort ? "text-ink" : "text-ink-3",
                  )}
                >
                  {column.label}
                  {sort === column.sort ? (
                    order === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />
                  ) : (
                    <ChevronsUpDown className="size-3 opacity-40" />
                  )}
                </button>
              ) : (
                <span className="text-[12px] font-medium text-ink-3">{column.label}</span>
              )}
            </div>
          ))}
        </div>
        {loading && !docs.length
          ? [0, 1, 2, 3, 4].map((i) => (
              <div key={i} className="border-b border-line/70 px-5 py-3.5">
                <Skeleton className="h-5 w-2/3" />
              </div>
            ))
          : docs.map((doc) => (
              <div
                key={doc.id}
                role="row"
                tabIndex={0}
                onClick={() => navigate(doc.status === "needs_review" ? `/review/${doc.id}` : `/documents/${doc.id}`)}
                onKeyDown={(e) => e.key === "Enter" && navigate(`/documents/${doc.id}`)}
                className="grid cursor-pointer items-center gap-4 border-b border-line/70 px-5 py-2.5 transition-colors last:border-b-0 hover:bg-subtle focus-visible:bg-brand-50/50 focus-visible:outline-none"
                style={{ gridTemplateColumns: template }}
              >
                {columns.map((column) => (
                  <div key={column.key} role="cell" className={clsx("min-w-0", column.align === "right" && "text-right")}>
                    {column.render(doc)}
                  </div>
                ))}
              </div>
            ))}
        {!loading && !docs.length && empty}
      </div>
    </div>
  );
}
