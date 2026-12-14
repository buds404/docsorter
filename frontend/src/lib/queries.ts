import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { get, send } from "./api";
import type {
  CategoryInfo,
  DocEvent,
  DocumentDetail,
  DocumentSummary,
  Paged,
  ReviewEdits,
  SettingsView,
  Stats,
} from "./types";

export interface DocumentFilters {
  q?: string;
  status?: string[];
  category?: string;
  date_from?: string;
  date_to?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

function toQuery(filters: DocumentFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === "" || value === null) continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else params.set(key, String(value));
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

/** Poll while anything is still being processed, so the screen fills in by itself. */
const busy = (docs: { status: string }[] | undefined) =>
  docs?.some((d) => d.status === "queued" || d.status === "processing") ? 1500 : false;

export function useStats() {
  return useQuery({
    queryKey: ["stats"],
    queryFn: () => get<Stats>("/api/stats"),
    refetchInterval: (q) => (q.state.data?.in_progress ? 2000 : 15000),
  });
}

export function useDocuments(filters: DocumentFilters) {
  return useQuery({
    queryKey: ["documents", filters],
    queryFn: () => get<Paged<DocumentSummary>>(`/api/documents${toQuery(filters)}`),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => busy(q.state.data?.items),
  });
}

export function useDocument(id: number | undefined) {
  return useQuery({
    queryKey: ["document", id],
    queryFn: () => get<DocumentDetail>(`/api/documents/${id}`),
    enabled: id !== undefined && !Number.isNaN(id),
    refetchInterval: (q) => busy(q.state.data ? [q.state.data] : undefined),
  });
}

export function useCategories() {
  return useQuery({
    queryKey: ["categories"],
    queryFn: () => get<CategoryInfo[]>("/api/categories"),
    staleTime: 60_000,
  });
}

export function useEvents(page: number) {
  return useQuery({
    queryKey: ["events", page],
    queryFn: () => get<Paged<DocEvent>>(`/api/events?page=${page}&page_size=30`),
    placeholderData: keepPreviousData,
  });
}

export function useSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: () => get<SettingsView>("/api/settings") });
}

function useInvalidateAll() {
  const client = useQueryClient();
  return (doc?: DocumentDetail) => {
    if (doc) client.setQueryData(["document", doc.id], doc);
    void client.invalidateQueries({ queryKey: ["documents"] });
    void client.invalidateQueries({ queryKey: ["stats"] });
    void client.invalidateQueries({ queryKey: ["events"] });
  };
}

export function useReviewActions(id: number) {
  const refresh = useInvalidateAll();
  const base = `/api/documents/${id}`;
  return {
    save: useMutation({
      mutationFn: (edits: ReviewEdits) => send<DocumentDetail>("PATCH", base, edits),
      onSuccess: refresh,
    }),
    approve: useMutation({
      mutationFn: (edits: ReviewEdits) => send<DocumentDetail>("POST", `${base}/approve`, edits),
      onSuccess: refresh,
    }),
    reject: useMutation({
      mutationFn: (reason: string) => send<DocumentDetail>("POST", `${base}/reject`, { reason }),
      onSuccess: refresh,
    }),
    retry: useMutation({
      mutationFn: () => send<DocumentDetail>("POST", `${base}/retry`),
      onSuccess: refresh,
    }),
  };
}

export function useSaveFolders() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (folders: Record<string, string>) =>
      send<CategoryInfo[]>("PUT", "/api/settings/folders", { folders }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["settings"] });
      void client.invalidateQueries({ queryKey: ["categories"] });
      void client.invalidateQueries({ queryKey: ["documents"] });
      void client.invalidateQueries({ queryKey: ["document"] });
    },
  });
}
