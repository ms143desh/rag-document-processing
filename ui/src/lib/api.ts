import type {
  AgentResponse,
  CustomField,
  DocumentInfo,
  ExtractionResponse,
  Health,
  HistoryEntry,
  QueryResponse,
  SchemaName,
  SearchResponse,
  SummaryResponse,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    public detail: string | null,
    public requestId: string | null,
  ) {
    super(detail || code || `HTTP ${status}`);
  }
}

const API_KEY_STORAGE = "rag.apiKey";
export const getApiKey = () => localStorage.getItem(API_KEY_STORAGE) ?? "";
export const setApiKey = (key: string) =>
  key ? localStorage.setItem(API_KEY_STORAGE, key) : localStorage.removeItem(API_KEY_STORAGE);

function headers(json = true): HeadersInit {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  const key = getApiKey();
  if (key) h["X-API-Key"] = key;
  return h;
}

async function parseError(res: Response): Promise<ApiError> {
  let body: { error?: string; detail?: unknown; request_id?: string } = {};
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  const detail = Array.isArray(body.detail)
    ? body.detail.map((d: { loc?: string[]; msg?: string }) => `${d.loc?.slice(1).join(".")}: ${d.msg}`).join("; ")
    : (body.detail as string | undefined) ?? null;
  return new ApiError(res.status, body.error ?? res.statusText, detail, body.request_id ?? null);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { ...headers(init?.body !== undefined), ...init?.headers } });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the API. Is the server running?", null);
  }
  if (!res.ok) throw await parseError(res);
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

/** Upload with progress events (fetch has no upload progress). */
export function uploadDocuments(
  files: File[],
  force: boolean,
  onProgress: (fraction: number) => void,
): Promise<DocumentInfo[]> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f, f.name));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/documents${force ? "?force=true" : ""}`);
    const key = getApiKey();
    if (key) xhr.setRequestHeader("X-API-Key", key);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError(0, "network_error", "Upload failed: cannot reach the API.", null));
    xhr.onload = () => {
      let body: Record<string, unknown> = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* ignore */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as unknown as DocumentInfo[]);
      else
        reject(
          new ApiError(
            xhr.status,
            (body.error as string) ?? "upload_failed",
            (body.detail as string) ?? xhr.statusText,
            (body.request_id as string) ?? null,
          ),
        );
    };
    xhr.send(form);
  });
}

export const api = {
  health: () => request<Health>("/health"),
  listDocuments: () => request<DocumentInfo[]>("/documents"),
  deleteDocument: (id: string) => request<{ deleted: boolean }>(`/documents/${id}`, { method: "DELETE" }),
  reindexDocument: (id: string) => post<DocumentInfo>(`/documents/${id}/reindex`),
  reindexAll: () => post<DocumentInfo[]>("/documents/reindex"),
  summarize: (id: string) => post<SummaryResponse>(`/documents/${id}/summary`),
  search: (query: string, top_k: number, document_ids?: string[]) =>
    post<SearchResponse>("/search", { query, top_k, document_ids: document_ids?.length ? document_ids : null }),
  query: (question: string, top_k: number, document_ids?: string[]) =>
    post<QueryResponse>("/query", { question, top_k, document_ids: document_ids?.length ? document_ids : null }),
  extract: (document_id: string, schema_name: SchemaName, custom_fields?: CustomField[], instructions?: string) =>
    post<ExtractionResponse>("/extract", {
      document_id,
      schema_name,
      custom_fields: schema_name === "custom" ? custom_fields : null,
      instructions: instructions?.trim() || null,
    }),
  history: () => request<HistoryEntry[]>("/history?limit=200"),
  clearHistory: () => request<{ deleted: number }>("/history", { method: "DELETE" }),
  deleteHistoryEntry: (id: string) => request<{ deleted: number }>(`/history/${id}`, { method: "DELETE" }),
  agent: (instruction: string, document_ids?: string[]) =>
    post<AgentResponse>("/agent", { instruction, document_ids: document_ids?.length ? document_ids : null }),
};

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 401) return "Unauthorized - set the API key in Settings.";
    return e.detail || e.code;
  }
  return e instanceof Error ? e.message : String(e);
}
