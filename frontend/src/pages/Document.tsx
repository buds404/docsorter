import { ChevronLeft } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { EmptyState, Spinner } from "../components/ui";
import { CategoryLabel } from "../lib/categories";
import { useDocument } from "../lib/queries";
import { ReviewWorkspace } from "./Review";

export function DocumentPage() {
  const params = useParams();
  const navigate = useNavigate();
  const { data: doc, isLoading, error } = useDocument(Number(params.id));

  return (
    <div className="flex h-[calc(100vh-56px)] min-h-0 flex-col">
      <div className="flex items-center gap-3 border-b border-line px-4 py-2.5 lg:px-6">
        <button onClick={() => navigate(-1)} className="inline-flex items-center gap-1 text-[13px] text-ink-3 hover:text-ink">
          <ChevronLeft className="size-4" /> Back
        </button>
        {doc && (
          <span className="text-[13px] text-ink-4">
            / <Link to="/documents" className="hover:text-ink">All documents</Link> /{" "}
            <CategoryLabel category={doc.category} label={doc.category_label} />
          </span>
        )}
      </div>
      {doc ? (
        <ReviewWorkspace doc={doc} />
      ) : isLoading ? (
        <div className="flex flex-1 items-center justify-center">
          <Spinner />
        </div>
      ) : (
        <EmptyState icon={<ChevronLeft className="size-5" />} title="Document not found">
          {error?.message ?? "It may have been removed."}
        </EmptyState>
      )}
    </div>
  );
}
