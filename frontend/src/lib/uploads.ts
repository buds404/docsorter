// Upload queue that lives outside React, so uploads keep going when the user moves to
// another page. Files are sent one per request (three at a time) to show real progress.

import { useSyncExternalStore } from "react";

import { ApiError, uploadFile } from "./api";

export type UploadState = "waiting" | "uploading" | "uploaded" | "duplicate" | "error";

export interface UploadItem {
  id: string;
  name: string;
  size: number;
  progress: number;
  state: UploadState;
  documentId?: number;
  message?: string;
}

const CONCURRENCY = 3;
const EXTENSIONS = ["pdf", "png", "jpg", "jpeg", "tif", "tiff", "docx", "txt"];

let items: UploadItem[] = [];
const files = new Map<string, File>();
const listeners = new Set<() => void>();
let active = 0;
let counter = 0;

function emit() {
  items = [...items];
  listeners.forEach((listener) => listener());
}

function update(id: string, patch: Partial<UploadItem>) {
  items = items.map((item) => (item.id === id ? { ...item, ...patch } : item));
  listeners.forEach((listener) => listener());
}

/** Checks that can be done before sending anything. The server checks everything again. */
export function precheck(file: File, maxMb: number): string | null {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (!EXTENSIONS.includes(ext)) return "Unsupported file type. Use PDF, PNG, JPG, TIFF, DOCX or TXT.";
  if (file.size === 0) return "The file is empty";
  if (file.size > maxMb * 1024 * 1024) return `The file is larger than ${maxMb} MB`;
  return null;
}

function pump() {
  while (active < CONCURRENCY) {
    const next = items.find((item) => item.state === "waiting");
    if (!next) return;
    const file = files.get(next.id);
    if (!file) return;
    active += 1;
    update(next.id, { state: "uploading" });
    uploadFile(file, (progress) => update(next.id, { progress }))
      .then((result) => {
        if (result.ok) update(next.id, { state: "uploaded", progress: 1, documentId: result.document_id });
        else if (result.duplicate)
          update(next.id, { state: "duplicate", documentId: result.existing_id, message: result.error });
        else update(next.id, { state: "error", message: result.error ?? "The upload failed" });
      })
      .catch((error: unknown) => {
        update(next.id, {
          state: "error",
          message: error instanceof ApiError ? error.message : "The upload failed",
        });
      })
      .finally(() => {
        files.delete(next.id);
        active -= 1;
        pump();
      });
  }
}

export function addFiles(list: FileList | File[], maxMb: number) {
  for (const file of Array.from(list)) {
    const id = `u${++counter}`;
    const problem = precheck(file, maxMb);
    items.push({
      id,
      name: file.name,
      size: file.size,
      progress: 0,
      state: problem ? "error" : "waiting",
      message: problem ?? undefined,
    });
    if (!problem) files.set(id, file);
  }
  emit();
  pump();
}

export function clearFinished() {
  items = items.filter((item) => item.state === "waiting" || item.state === "uploading");
  emit();
}

export function useUploads(): UploadItem[] {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => items,
  );
}
