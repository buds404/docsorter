import { File, FileText, Landmark, ReceiptText, ShoppingCart, WalletCards } from "lucide-react";
import type { LucideIcon } from "lucide-react";

// One quiet icon per category instead of a colour per category: easier to scan, and the
// interface stays calm.
export const CATEGORY_ICON: Record<string, LucideIcon> = {
  invoice: FileText,
  receipt: ReceiptText,
  bank_statement: Landmark,
  purchase_order: ShoppingCart,
  expense_report: WalletCards,
  other: File,
};

export function CategoryLabel({ category, label }: { category: string | null; label: string | null }) {
  if (!category) return <span className="text-ink-4">–</span>;
  const Icon = CATEGORY_ICON[category] ?? File;
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-ink-2">
      <Icon className="size-3.5 text-ink-3" strokeWidth={1.75} />
      {label}
    </span>
  );
}
