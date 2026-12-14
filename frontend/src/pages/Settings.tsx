import { clsx } from "clsx";
import { Check, Cloud, Cpu, ListOrdered, RotateCcw } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";

import { Button, Card, CardHeader, Input, PageHeader, Pill, Skeleton } from "../components/ui";
import { ApiError } from "../lib/api";
import { CATEGORY_ICON } from "../lib/categories";
import { percent } from "../lib/format";
import { useSaveFolders, useSettings } from "../lib/queries";
import type { SettingsView } from "../lib/types";

function Row({ label, hint, env, children }: { label: string; hint?: string; env?: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 px-5 py-3.5 sm:grid-cols-[240px_1fr] sm:gap-6">
      <div>
        <div className="text-[13px] font-medium">{label}</div>
        {hint && <div className="text-[12px] text-ink-3">{hint}</div>}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-2">
        {children}
        {env && <code className="ml-auto font-mono text-[11px] text-ink-4">{env}</code>}
      </div>
    </div>
  );
}

function OnOff({ on, onText = "On", offText = "Off" }: { on: boolean; onText?: string; offText?: string }) {
  return <Pill tone={on ? "ok" : "neutral"}>{on ? onText : offText}</Pill>;
}

const PROVIDER: Record<string, { label: string; detail: (s: SettingsView) => string; icon: typeof Cpu }> = {
  ollama: { label: "Local AI (Ollama)", detail: (s) => `${s.ollama_model}, runs on this computer`, icon: Cpu },
  claude: {
    label: "Claude API",
    detail: (s) => (s.claude_configured ? `${s.claude_model}, cloud` : "Not configured: no API key set"),
    icon: Cloud,
  },
  rules: { label: "Rules", detail: () => "Keyword and pattern matching, always available offline", icon: ListOrdered },
};

function preview(template: string) {
  return template
    .replace(/\{year\}/g, "2026")
    .replace(/\{month_name\}/g, "December")
    .replace(/\{month\}/g, "12")
    .replace(/\{category\}/g, "Category");
}

function FolderEditor({ settings }: { settings: SettingsView }) {
  const save = useSaveFolders();
  const initial = Object.fromEntries(settings.categories.map((c) => [c.key, c.folder_template]));
  const [folders, setFolders] = useState<Record<string, string>>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);

  useEffect(() => setFolders(Object.fromEntries(settings.categories.map((c) => [c.key, c.folder_template]))), [settings.categories]);

  const dirty = settings.categories.some((c) => folders[c.key] !== c.folder_template);

  return (
    <Card>
      <CardHeader
        title="Folder structure"
        description={
          <>
            Where approved documents are filed, inside the documents folder. Use{" "}
            <code className="font-mono text-[12px]">{"{year}"}</code>, <code className="font-mono text-[12px]">{"{month_name}"}</code> and{" "}
            <code className="font-mono text-[12px]">{"{month}"}</code>. Files already filed are not moved.
          </>
        }
      />
      <div className="divide-y divide-line/70">
        {settings.categories.map((category) => {
          const Icon = CATEGORY_ICON[category.key] ?? ListOrdered;
          const value = folders[category.key] ?? "";
          const isDefault = value === category.default_folder_template;
          return (
            <div key={category.key} className="grid items-start gap-2 px-5 py-3 sm:grid-cols-[200px_1fr] sm:gap-6">
              <div className="flex items-center gap-2 pt-1.5 text-[13px] font-medium">
                <Icon className="size-4 text-ink-3" strokeWidth={1.75} />
                {category.plural}
              </div>
              <div>
                <div className="flex gap-2">
                  <Input
                    value={value}
                    className="font-mono text-[12px]"
                    invalid={Boolean(errors[category.key])}
                    onChange={(e) => {
                      setSaved(false);
                      setFolders((f) => ({ ...f, [category.key]: e.target.value }));
                    }}
                    aria-label={`Folder for ${category.plural}`}
                  />
                  <Button
                    variant="ghost"
                    size="md"
                    disabled={isDefault}
                    title="Reset to default"
                    aria-label="Reset to default"
                    onClick={() => setFolders((f) => ({ ...f, [category.key]: category.default_folder_template }))}
                  >
                    <RotateCcw className="size-3.5" />
                  </Button>
                </div>
                <p className={clsx("mt-1 text-[12px]", errors[category.key] ? "text-bad" : "text-ink-4")}>
                  {errors[category.key] ?? (
                    <>
                      e.g. <span className="font-mono">Documents/{preview(value)}/</span>
                    </>
                  )}
                </p>
              </div>
            </div>
          );
        })}
      </div>
      <div className="flex items-center justify-end gap-3 border-t border-line/70 px-5 py-3">
        {saved && (
          <span className="inline-flex items-center gap-1 text-[13px] text-ok">
            <Check className="size-4" /> Saved
          </span>
        )}
        <Button
          variant="primary"
          disabled={!dirty}
          loading={save.isPending}
          onClick={() => {
            setErrors({});
            save.mutate(folders, {
              onSuccess: () => setSaved(true),
              onError: (error) => error instanceof ApiError && setErrors(error.errors),
            });
          }}
        >
          Save folders
        </Button>
      </div>
    </Card>
  );
}

export function SettingsPage() {
  const { data: settings } = useSettings();
  if (!settings) {
    return (
      <>
        <PageHeader title="Settings" />
        <Skeleton className="h-72 rounded-xl" />
      </>
    );
  }
  return (
    <>
      <PageHeader
        title="Settings"
        description="Folders can be changed here. Everything else is set in the .env file on the server, so secrets never pass through the browser."
      />
      <div className="space-y-6">
        <Card>
          <CardHeader title="AI and privacy" description="Providers are tried in this order. If one is unavailable, the next one is used." />
          <ol className="divide-y divide-line/70">
            {settings.providers.map((name, index) => {
              const provider = PROVIDER[name];
              if (!provider) return null;
              const Icon = provider.icon;
              return (
                <li key={name} className="flex items-center gap-3 px-5 py-3">
                  <span className="tabular w-4 text-[12px] text-ink-4">{index + 1}</span>
                  <div className="flex size-8 items-center justify-center rounded-lg bg-canvas text-ink-2 ring-1 ring-line">
                    <Icon className="size-4" strokeWidth={1.75} />
                  </div>
                  <div>
                    <div className="text-[13px] font-medium">{provider.label}</div>
                    <div className="text-[12px] text-ink-3">{provider.detail(settings)}</div>
                  </div>
                </li>
              );
            })}
          </ol>
          <div className="divide-y divide-line/70 border-t border-line/70">
            <Row label="Mask personal data" hint="Before any text is sent to a cloud AI" env="DOCUFLOW_REDACT_PII">
              <OnOff on={settings.redact_pii} />
            </Row>
            <Row label="Change providers" env="DOCUFLOW_PROVIDERS">
              <span className="text-ink-3">For example <code className="font-mono text-[12px]">ollama,rules</code> or <code className="font-mono text-[12px]">claude,rules</code></span>
            </Row>
          </div>
        </Card>

        <Card>
          <CardHeader title="Processing" />
          <div className="divide-y divide-line/70">
            <Row label="Confidence threshold" hint="Below this, a result is marked for a closer look" env="DOCUFLOW_CONFIDENCE_THRESHOLD">
              {percent(settings.confidence_threshold)}
            </Row>
            <Row label="Approve automatically" hint="File confident results without review" env="DOCUFLOW_AUTO_APPROVE">
              <OnOff on={settings.auto_approve} offText="Off: every document is reviewed" />
            </Row>
            <Row label="OCR for scans and photos" env="DOCUFLOW_OCR_ENABLED">
              <OnOff on={settings.ocr_enabled && settings.ocr_available} onText="Available" offText={settings.ocr_enabled ? "Tesseract not installed" : "Off"} />
            </Row>
            <Row label="Folder watcher originals" hint="Files dropped in the inbox folder" env="DOCUFLOW_KEEP_ORIGINALS">
              {settings.keep_originals ? "Kept in the inbox" : "Moved out of the inbox"}
            </Row>
            <Row label="Limits" env="DOCUFLOW_MAX_FILE_MB">
              {settings.max_file_mb} MB per file, first {settings.max_pages} pages read
            </Row>
          </div>
        </Card>

        <FolderEditor settings={settings} />

        <Card>
          <CardHeader title="Storage" />
          <div className="divide-y divide-line/70">
            <Row label="Documents folder" env="DOCUFLOW_OUTPUT_DIR">
              <code className="font-mono text-[12px] break-all">{settings.storage.documents}</code>
            </Row>
            <Row label="Inbox folder" hint="Files dropped here are picked up automatically" env="DOCUFLOW_INBOX_DIR">
              <code className="font-mono text-[12px] break-all">{settings.storage.inbox}</code>
            </Row>
            <Row label="Database" env="DOCUFLOW_DATABASE_URL">
              {settings.storage.database}
            </Row>
          </div>
        </Card>
      </div>
    </>
  );
}
