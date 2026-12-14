import { SearchX, X } from "lucide-react";
import { useSearchParams } from "react-router";

import { COLUMNS, DocumentTable } from "../components/DocumentTable";
import { Button, Card, EmptyState, Input, PageHeader, Pagination, Segmented, Select } from "../components/ui";
import { useCategories, useDocuments } from "../lib/queries";

const STATUS_TABS = [
  { value: "", label: "All" },
  { value: "needs_review", label: "Needs review" },
  { value: "approved", label: "Filed" },
  { value: "failed", label: "Failed" },
  { value: "rejected", label: "Rejected" },
] as const;

export function DocumentsPage() {
  const [params, setParams] = useSearchParams();
  const categories = useCategories();
  const q = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const category = params.get("category") ?? "";
  const dateFrom = params.get("from") ?? "";
  const dateTo = params.get("to") ?? "";
  const sort = params.get("sort") ?? "created_at";
  const order = (params.get("order") as "asc" | "desc") ?? "desc";
  const page = Number(params.get("page") ?? 1);

  const { data, isFetching } = useDocuments({
    q: q || undefined,
    status: status ? [status] : undefined,
    category: category || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    sort,
    order,
    page,
    page_size: 25,
  });

  const set = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!("page" in changes)) next.delete("page");
    setParams(next, { replace: true });
  };

  const filtered = Boolean(q || status || category || dateFrom || dateTo);

  return (
    <>
      <PageHeader title="All documents" description="Search by vendor, number, amount, file name or any text inside the documents." />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-line/70 px-5 py-3">
          <Segmented value={status} onChange={(value) => set({ status: value })} options={STATUS_TABS.map((t) => ({ ...t }))} />
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Input
              key={q}
              defaultValue={q}
              placeholder="Search…"
              className="w-52"
              aria-label="Search"
              onKeyDown={(e) => e.key === "Enter" && set({ q: e.currentTarget.value.trim() })}
              onBlur={(e) => e.currentTarget.value.trim() !== q && set({ q: e.currentTarget.value.trim() })}
            />
            <Select value={category} onChange={(e) => set({ category: e.target.value })} aria-label="Type">
              <option value="">All types</option>
              {categories.data?.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.plural}
                </option>
              ))}
            </Select>
            <div className="flex items-center gap-1.5 text-[12px] text-ink-3">
              <Input type="date" value={dateFrom} onChange={(e) => set({ from: e.target.value })} className="w-[136px]" aria-label="Document date from" />
              to
              <Input type="date" value={dateTo} onChange={(e) => set({ to: e.target.value })} className="w-[136px]" aria-label="Document date to" />
            </div>
            {filtered && (
              <Button variant="ghost" size="sm" icon={<X className="size-3.5" />} onClick={() => setParams({}, { replace: true })}>
                Clear
              </Button>
            )}
          </div>
        </div>
        <DocumentTable
          docs={data?.items ?? []}
          loading={isFetching && !data}
          columns={[COLUMNS.document!, COLUMNS.category!, COLUMNS.date!, COLUMNS.amount!, COLUMNS.status!, COLUMNS.uploaded!]}
          sort={sort}
          order={order}
          onSort={(column) => set({ sort: column, order: sort === column && order === "desc" ? "asc" : "desc" })}
          empty={
            <EmptyState icon={<SearchX className="size-5" />} title={filtered ? "No matching documents" : "No documents yet"}>
              {filtered ? "Try a different search or clear the filters." : "Uploaded documents will appear here."}
            </EmptyState>
          }
        />
        {data && data.total > 0 && (
          <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={(p) => set({ page: String(p) })} />
        )}
      </Card>
    </>
  );
}
