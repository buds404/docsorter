// Small fetch wrapper: adds the CSRF token (or API token), and turns API errors into
// ApiError with a readable message.

import type { SessionInfo } from "./types";

const TOKEN_KEY = "docuflow-api-token";
let csrfToken = "";

export class ApiError extends Error {
  status: number;
  errors: Record<string, string>;
  existingId?: number;

  constructor(status: number, message: string, errors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.errors = errors;
  }
}

export function getApiToken(): string {
  return sessionStorage.getItem(TOKEN_KEY) ?? "";
}

export function setApiToken(token: string): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = getApiToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;
  return headers;
}

async function parseError(response: Response): Promise<ApiError> {
  let message = `Request failed (${response.status})`;
  let errors: Record<string, string> = {};
  let existingId: number | undefined;
  try {
    const body = await response.json();
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail)) message = "Some values are not valid";
    if (body.errors) errors = body.errors;
    if (typeof body.existing_id === "number") existingId = body.existing_id;
  } catch {
    // not JSON: keep the generic message
  }
  const error = new ApiError(response.status, message, errors);
  error.existingId = existingId;
  return error;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...authHeaders() };
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    ...init,
    headers: { ...headers, ...(init.headers as Record<string, string> | undefined) },
    credentials: "same-origin",
  });
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

export const get = <T>(path: string) => api<T>(path);
export const send = <T>(method: "POST" | "PATCH" | "PUT", path: string, body?: unknown) =>
  api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export async function loadSession(): Promise<SessionInfo> {
  const session = await get<SessionInfo>("/api/session");
  csrfToken = session.csrf_token;
  return session;
}

/** Fetch a protected binary (preview image, download) as an object URL. */
export async function fetchBlobUrl(path: string): Promise<string> {
  const response = await fetch(path, { headers: authHeaders(), credentials: "same-origin" });
  if (!response.ok) throw await parseError(response);
  return URL.createObjectURL(await response.blob());
}

/** Upload one file with progress events (fetch has no upload progress). */
export function uploadFile(
  file: File,
  onProgress: (fraction: number) => void,
): Promise<import("./types").UploadResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload");
    for (const [key, value] of Object.entries(authHeaders())) xhr.setRequestHeader(key, value);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      try {
        const body = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300 && body.results?.[0]) resolve(body.results[0]);
        else reject(new ApiError(xhr.status, body.detail ?? "The upload failed"));
      } catch {
        reject(new ApiError(xhr.status, "The upload failed"));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "Could not reach DocuFlow. Is it running?"));
    const form = new FormData();
    form.append("files", file, file.name);
    xhr.send(form);
  });
}
