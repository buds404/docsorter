import { File, ImageIcon } from "lucide-react";

import type { DocumentSummary } from "../lib/types";

/** File name with a small type icon, and the key party/reference underneath. */
export function DocumentName({ doc, showFinal = false }: { doc: DocumentSummary; showFinal?: boolean }) {
  const Icon = doc.file_kind && ["png", "jpg", "tiff"].includes(doc.file_kind) ? ImageIcon : File;
  const name = showFinal && doc.final_filename ? doc.final_filename : doc.original_name;
  const sub = [doc.party_name, doc.reference].filter(Boolean).join(" · ");
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-canvas text-ink-3 ring-1 ring-line ring-inset">
        <Icon className="size-4" strokeWidth={1.6} />
      </div>
      <div className="min-w-0">
        <div className="truncate font-medium text-ink" title={name}>
          {name}
        </div>
        <div className="truncate text-[12px] text-ink-3">{sub || doc.file_kind?.toUpperCase()}</div>
      </div>
    </div>
  );
}
