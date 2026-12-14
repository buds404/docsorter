// Small, reusable building blocks. Styling lives here so pages stay readable.

import { clsx } from "clsx";
import { ChevronLeft, ChevronRight, LoaderCircle } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { forwardRef } from "react";

import { STATUS_LABEL } from "../lib/status";
import type { Status } from "../lib/types";

// ------------------------------------------------------------------ Button

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-brand-700 text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.12)] hover:bg-brand-800 active:bg-brand-900 disabled:bg-brand-300",
  secondary:
    "bg-surface text-ink shadow-card hover:bg-subtle active:bg-canvas disabled:text-ink-4",
  ghost: "text-ink-2 hover:bg-black/[0.04] hover:text-ink active:bg-black/[0.06] disabled:text-ink-4",
  danger: "bg-surface text-bad shadow-card hover:bg-bad-bg disabled:text-ink-4",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md";
  icon?: ReactNode;
  loading?: boolean;
  shortcut?: string;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", icon, loading, shortcut, className, children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      disabled={disabled || loading}
      className={clsx(
        "inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap transition-colors select-none disabled:cursor-not-allowed",
        size === "sm" ? "h-7 px-2.5 text-[13px]" : "h-8 px-3 text-[13px]",
        VARIANTS[variant],
        className,
      )}
      {...rest}
    >
      {loading ? <LoaderCircle className="size-3.5 animate-spin" /> : icon}
      {children}
      {shortcut && (
        <Kbd className={clsx("max-sm:hidden", variant === "primary" && "border-white/25 bg-white/10 text-white/80")}>
          {shortcut}
        </Kbd>
      )}
    </button>
  );
});

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={clsx(
        "ml-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded border border-line bg-subtle px-1 font-sans text-[11px] font-medium text-ink-3",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

// ------------------------------------------------------------------ Badges

const STATUS_STYLE: Record<Status, string> = {
  queued: "bg-canvas text-ink-3 ring-line",
  processing: "bg-brand-50 text-brand-700 ring-brand-200",
  needs_review: "bg-review-bg text-review ring-review-line",
  approved: "bg-ok-bg text-ok ring-ok-line",
  failed: "bg-bad-bg text-bad ring-bad-line",
  rejected: "bg-canvas text-ink-3 ring-line",
};

export function StatusBadge({ status }: { status: Status }) {
  return (
    <span
      className={clsx(
        "inline-flex h-5 items-center gap-1 rounded-full px-2 text-[12px] font-medium whitespace-nowrap ring-1 ring-inset",
        STATUS_STYLE[status],
      )}
    >
      {status === "processing" && <LoaderCircle className="size-3 animate-spin" />}
      {STATUS_LABEL[status]}
    </span>
  );
}

export function Pill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "review" | "ok" | "bad" | "brand";
  className?: string;
}) {
  return (
    <span
      className={clsx(
        "inline-flex h-5 items-center gap-1 rounded px-1.5 text-[12px] font-medium whitespace-nowrap",
        {
          neutral: "bg-black/[0.045] text-ink-2",
          review: "bg-review-bg text-review",
          ok: "bg-ok-bg text-ok",
          bad: "bg-bad-bg text-bad",
          brand: "bg-brand-50 text-brand-700",
        }[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Confidence as a short bar plus number; amber below the review threshold. */
export function Confidence({ value, threshold = 0.8 }: { value: number | null; threshold?: number }) {
  if (value == null) return <span className="text-ink-4">–</span>;
  const low = value < threshold;
  return (
    <span className="inline-flex items-center gap-2" title={`${Math.round(value * 100)}% confidence`}>
      <span className="h-1 w-10 overflow-hidden rounded-full bg-black/[0.07]">
        <span
          className={clsx("block h-full rounded-full", low ? "bg-review" : "bg-ink-2")}
          style={{ width: `${Math.max(4, Math.round(value * 100))}%` }}
        />
      </span>
      <span className={clsx("tabular text-[12px]", low ? "font-medium text-review" : "text-ink-3")}>
        {Math.round(value * 100)}%
      </span>
    </span>
  );
}

// ------------------------------------------------------------------ Layout

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={clsx("rounded-xl bg-surface shadow-card", className)}>{children}</section>;
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="flex items-start justify-between gap-4 border-b border-line/70 px-5 py-3.5">
      <div className="min-w-0">
        <h2 className="text-[14px] font-semibold">{title}</h2>
        {description && <p className="mt-0.5 text-[13px] text-ink-3">{description}</p>}
      </div>
      {action}
    </header>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[22px] leading-7 font-semibold">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-[14px] text-ink-3">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  children,
  action,
  className,
}: {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={clsx("flex flex-col items-center justify-center px-6 py-14 text-center", className)}>
      <div className="mb-3 flex size-10 items-center justify-center rounded-lg bg-canvas text-ink-3 ring-1 ring-line">
        {icon}
      </div>
      <h3 className="text-[14px] font-semibold">{title}</h3>
      {children && <p className="mt-1 max-w-sm text-[13px] text-ink-3">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("animate-pulse rounded bg-black/[0.06]", className)} />;
}

export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle className={clsx("size-4 animate-spin text-ink-3", className)} />;
}

// ------------------------------------------------------------------ Forms

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  function Input({ className, invalid, ...rest }, ref) {
    return (
      <input
        ref={ref}
        className={clsx(
          "h-8 w-full rounded-md bg-surface px-2.5 text-[13px] text-ink shadow-[0_0_0_1px_var(--color-line-strong)] transition-shadow placeholder:text-ink-4 hover:shadow-[0_0_0_1px_var(--color-ink-4)] focus:shadow-[0_0_0_1px_var(--color-brand-500),0_0_0_3px_var(--color-brand-100)] focus:outline-none disabled:bg-subtle disabled:text-ink-3",
          invalid && "shadow-[0_0_0_1px_var(--color-bad)]!",
          className,
        )}
        {...rest}
      />
    );
  },
);

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={clsx(
        "h-8 rounded-md bg-surface pr-7 pl-2.5 text-[13px] text-ink shadow-[0_0_0_1px_var(--color-line-strong)] hover:shadow-[0_0_0_1px_var(--color-ink-4)] focus:shadow-[0_0_0_1px_var(--color-brand-500),0_0_0_3px_var(--color-brand-100)] focus:outline-none",
        "select-chevron appearance-none",
        className,
      )}
      {...rest}
    >
      {children}
    </select>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { value: T; label: string; count?: number }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="inline-flex rounded-lg bg-black/[0.045] p-0.5" role="tablist">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={value === option.value}
          onClick={() => onChange(option.value)}
          className={clsx(
            "inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[13px] font-medium transition-colors",
            value === option.value ? "bg-surface text-ink shadow-card" : "text-ink-3 hover:text-ink",
          )}
        >
          {option.label}
          {option.count !== undefined && (
            <span className="tabular text-[12px] font-normal text-ink-4">{option.count}</span>
          )}
        </button>
      ))}
    </div>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="flex items-center justify-between gap-4 border-t border-line/70 px-4 py-2.5 text-[13px] text-ink-3">
      <span className="tabular">
        {from.toLocaleString()}–{to.toLocaleString()} of {total.toLocaleString()}
      </span>
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">
          <ChevronLeft className="size-4" />
        </Button>
        <span className="tabular px-1">
          {page} / {pages}
        </span>
        <Button variant="ghost" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">
          <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  );
}
