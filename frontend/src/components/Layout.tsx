import { clsx } from "clsx";
import {
  FolderTree,
  History,
  Inbox,
  LayoutGrid,
  ListChecks,
  Menu,
  Search,
  Settings,
  Upload,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { useSettings, useStats } from "../lib/queries";
import { useSession } from "../lib/session";
import { Button, Kbd } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  count?: number;
  end?: boolean;
}

export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
        <rect width="32" height="32" rx="8" className="fill-brand-700" />
        <path d="M10 8h8l5 5v11a1 1 0 0 1-1 1H10a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z" fill="#fff" />
        <path d="M18 8v5h5" className="fill-brand-200" />
        <path
          d="M12.5 18.5l2.5 2.5 5-5"
          fill="none"
          className="stroke-brand-700"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <div className="leading-tight">
        <div className="text-[14px] font-semibold tracking-[-0.01em]">DocuFlow AI</div>
        <div className="text-[11px] text-ink-4">Document processing</div>
      </div>
    </div>
  );
}

function SideNav({ onNavigate }: { onNavigate?: () => void }) {
  const stats = useStats();
  const settings = useSettings();
  const session = useSession();
  const review = stats.data?.needs_review ?? 0;

  const primary: NavItem[] = [
    { to: "/", label: "Dashboard", icon: LayoutGrid, end: true },
    { to: "/upload", label: "Upload documents", icon: Upload },
    { to: "/review", label: "Review queue", icon: ListChecks, count: review },
    { to: "/documents", label: "All documents", icon: Inbox },
    { to: "/categories", label: "Categories", icon: FolderTree },
    { to: "/history", label: "Processing history", icon: History },
  ];

  const ai = settings.data?.providers[0];
  const aiLabel =
    ai === "ollama"
      ? `Local AI · ${settings.data?.ollama_model}`
      : ai === "claude"
        ? "Claude API"
        : "Rules mode (offline)";

  return (
    <nav className="flex h-full flex-col px-3 py-4">
      <div className="px-2 pb-5">
        <Logo />
      </div>
      <ul className="space-y-0.5">
        {primary.map((item) => (
          <NavRow key={item.to} item={item} onNavigate={onNavigate} />
        ))}
      </ul>
      <div className="mt-auto space-y-3">
        <ul>
          <NavRow item={{ to: "/settings", label: "Settings", icon: Settings }} onNavigate={onNavigate} />
        </ul>
        {settings.data && (
          <div className="mx-2 rounded-lg border border-line bg-surface/60 px-3 py-2.5 text-[12px]">
            <div className="flex items-center gap-1.5 font-medium text-ink-2">
              <span className="size-1.5 rounded-full bg-ok" />
              {aiLabel}
            </div>
            <div className="mt-0.5 text-ink-4">
              {ai === "claude" ? "Personal data is masked first" : "Documents stay on this computer"}
            </div>
          </div>
        )}
        <div className="px-2 text-[11px] text-ink-4">Version {session.version}</div>
      </div>
    </nav>
  );
}

function NavRow({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  const Icon = item.icon;
  return (
    <li>
      <NavLink
        to={item.to}
        end={item.end}
        onClick={onNavigate}
        className={({ isActive }) =>
          clsx(
            "group flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] font-medium transition-colors",
            isActive ? "bg-surface text-ink shadow-card" : "text-ink-2 hover:bg-black/[0.04] hover:text-ink",
          )
        }
      >
        {({ isActive }) => (
          <>
            <Icon
              className={clsx("size-4", isActive ? "text-brand-700" : "text-ink-3 group-hover:text-ink-2")}
              strokeWidth={1.75}
            />
            <span className="flex-1">{item.label}</span>
            {item.count ? (
              <span className="tabular rounded-full bg-review-bg px-1.5 text-[11px] leading-[18px] font-semibold text-review ring-1 ring-review-line ring-inset">
                {item.count}
              </span>
            ) : null}
          </>
        )}
      </NavLink>
    </li>
  );
}

function GlobalSearch() {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState("");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) {
        event.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <form
      role="search"
      className="relative w-full max-w-md"
      onSubmit={(event) => {
        event.preventDefault();
        navigate(`/documents?q=${encodeURIComponent(value.trim())}`);
        input.current?.blur();
      }}
    >
      <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-ink-4" />
      <input
        ref={input}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="Search vendors, numbers, file names, text…"
        aria-label="Search documents"
        className="h-8 w-full rounded-md bg-black/[0.035] pr-9 pl-8 text-[13px] placeholder:text-ink-4 focus:bg-surface focus:shadow-[0_0_0_1px_var(--color-brand-500),0_0_0_3px_var(--color-brand-100)] focus:outline-none"
      />
      <Kbd className="absolute top-1/2 right-2 -translate-y-1/2">/</Kbd>
    </form>
  );
}

export function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const fullBleed = location.pathname.startsWith("/review") || /^\/documents\/\d+/.test(location.pathname);

  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <aside className="sticky top-0 hidden h-screen border-r border-line bg-canvas lg:block">
        <SideNav />
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink/20" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 animate-fade-in bg-canvas shadow-pop">
            <button
              className="absolute top-4 right-3 rounded p-1 text-ink-3 hover:bg-black/5"
              onClick={() => setOpen(false)}
              aria-label="Close menu"
            >
              <X className="size-4" />
            </button>
            <SideNav onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-canvas/85 px-4 backdrop-blur lg:px-8">
          <button
            className="rounded p-1.5 text-ink-2 hover:bg-black/5 lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu className="size-5" />
          </button>
          <GlobalSearch />
          <div className="ml-auto">
            <Button variant="primary" icon={<Upload className="size-3.5" />} onClick={() => navigate("/upload")}>
              Upload
            </Button>
          </div>
        </header>
        <main className={clsx("flex-1", fullBleed ? "" : "mx-auto w-full max-w-[1240px] px-4 py-7 lg:px-8")}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
