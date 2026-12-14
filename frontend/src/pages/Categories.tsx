import { FolderOpen } from "lucide-react";
import { Link } from "react-router";

import { Card, PageHeader, Skeleton } from "../components/ui";
import { CATEGORY_ICON } from "../lib/categories";
import { useCategories, useStats } from "../lib/queries";

function example(template: string) {
  return template.replace("{year}", "2026").replace("{month_name}", "December").replace("{month}", "12");
}

export function CategoriesPage() {
  const categories = useCategories();
  const stats = useStats();
  const counts = Object.fromEntries((stats.data?.by_category ?? []).map((c) => [c.key, c]));

  return (
    <>
      <PageHeader
        title="Categories"
        description="The document types DocuFlow recognizes, the details it extracts for each, and where approved files go."
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {!categories.data &&
          [0, 1, 2].map((i) => <Skeleton key={i} className="h-64 rounded-xl" />)}
        {categories.data?.map((category) => {
          const Icon = CATEGORY_ICON[category.key] ?? FolderOpen;
          const count = counts[category.key];
          return (
            <Card key={category.key} className="flex flex-col">
              <div className="flex items-start gap-3 px-5 pt-5">
                <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                  <Icon className="size-4.5" strokeWidth={1.75} />
                </div>
                <div className="min-w-0">
                  <h2 className="font-semibold">{category.plural}</h2>
                  <p className="text-[13px] text-ink-3">{category.description}</p>
                </div>
              </div>
              <div className="px-5 pt-4">
                <h3 className="text-[12px] font-medium text-ink-3">Extracted details</h3>
                <ul className="mt-1.5 flex flex-wrap gap-1.5">
                  {category.fields.map((field) => (
                    <li key={field.key} className="rounded bg-black/[0.045] px-1.5 py-0.5 text-[12px] text-ink-2">
                      {field.label}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="mt-auto px-5 pt-4 pb-5">
                <h3 className="text-[12px] font-medium text-ink-3">Filed in</h3>
                <p className="mt-1 flex items-center gap-1.5 font-mono text-[12px] text-ink-2">
                  <FolderOpen className="size-3.5 text-ink-4" /> {example(category.folder_template)}/
                </p>
                <p className="mt-0.5 truncate font-mono text-[12px] text-ink-3">{category.file_prefix}_…</p>
              </div>
              <Link
                to={`/documents?category=${category.key}`}
                className="flex items-center justify-between border-t border-line/70 px-5 py-2.5 text-[13px] text-ink-3 hover:bg-subtle hover:text-ink"
              >
                <span>
                  <span className="tabular font-medium text-ink">{count?.total ?? 0}</span> documents ·{" "}
                  <span className="tabular">{count?.approved ?? 0}</span> filed
                </span>
                <span className="font-medium text-brand-700">View</span>
              </Link>
            </Card>
          );
        })}
      </div>
      <p className="mt-6 text-[13px] text-ink-3">
        Folders can be changed in <Link to="/settings" className="font-medium text-brand-700">Settings</Link>. New
        categories are added in one place in the code (<code className="font-mono text-[12px]">categories.py</code>).
      </p>
    </>
  );
}
