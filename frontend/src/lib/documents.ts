import type { QueryClient } from "@tanstack/react-query";
import { ApiError, apiFetch, toApiError, toQuery } from "@/lib/api";

export type DocStatus = "uploaded" | "processing" | "ready" | "failed";
export type DocVersion = { id: string; version_number: number; status: DocStatus };
export type Doc = {
  id: string;
  knowledge_base_id: string;
  filename: string;
  format: "pdf" | "docx" | "html" | "txt";
  checksum: string;
  size_bytes: number;
  page_count: number | null;
  source_uri: string | null;
  status: DocStatus;
  active_version_id: string | null;
  version_count: number;
  latest_version: DocVersion;
  created_at: string;
  updated_at: string;
};
export type DocDetail = Doc & { versions: DocVersion[] };
export type DocPage = { items: Doc[]; total: number; limit: number; offset: number };
export type DocCreated = { document: Doc; version: DocVersion };

export const listDocuments = (
  kb: string,
  params: { q?: string; status?: DocStatus; limit?: number; offset?: number },
) => apiFetch<DocPage>(`/knowledge-bases/${encodeURIComponent(kb)}/documents?${toQuery(params)}`);

export const getDocument = (id: string) => apiFetch<DocDetail>(`/documents/${encodeURIComponent(id)}`);

export const deleteDocument = (id: string) => apiFetch<void>(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" });

export const createVersion = (id: string) =>
  apiFetch<DocVersion>(`/documents/${encodeURIComponent(id)}/versions`, { method: "POST" });

export const loadSample = (kb: string) =>
  apiFetch<DocCreated>(`/knowledge-bases/${encodeURIComponent(kb)}/sample-document`, { method: "POST" });

/** The sample paper's attribution (spike S11); `source_uri` is the arXiv listing the sample route records. */
export const SAMPLE_PAPER = {
  title: "Attention Is All You Need",
  authors:
    "Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan N. Gomez, Lukasz Kaiser, Illia Polosukhin",
  source: "https://arxiv.org/abs/1706.03762v7",
};

// Mirrors the server defaults (MAX_UPLOAD_MB=50 and the validated formats); the server stays authoritative.
export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
const FORMATS: Record<string, { label: string; mime: string }> = {
  ".pdf": { label: "PDF", mime: "application/pdf" },
  ".docx": { label: "DOCX", mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" },
  ".html": { label: "HTML", mime: "text/html" },
  ".htm": { label: "HTML", mime: "text/html" },
  ".txt": { label: "TXT", mime: "text/plain" },
};
export const ACCEPT = [...Object.keys(FORMATS), ...new Set(Object.values(FORMATS).map((f) => f.mime))].join(",");

/** Cheap pre-flight for the picker: the detected format, or the message to show inline. */
export function checkFile(file: File): { format: string } | { error: string } {
  const format = FORMATS[file.name.slice(file.name.lastIndexOf(".")).toLowerCase()];
  if (!format) return { error: "Unsupported file type. Choose a PDF, DOCX, HTML or TXT file." };
  if (file.size > MAX_UPLOAD_BYTES) return { error: `File is larger than ${formatBytes(MAX_UPLOAD_BYTES)}.` };
  return { format: format.label };
}

export function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Every document mutation changes this list and each knowledge base's `document_count`. */
export function invalidateDocuments(queryClient: QueryClient, kb: string) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: ["documents", kb] }),
    queryClient.invalidateQueries({ queryKey: ["kbs"] }),
  ]);
}

export const documentFileUrl = (id: string) => `/api/v1/documents/${encodeURIComponent(id)}/file`;

/** fetch has no upload progress, so uploads use XHR; failures go through the same `toApiError` as `apiFetch`. */
export function uploadDocument(
  kb: string,
  file: File,
  on: { progress: (loaded: number, total: number) => void; sent: () => void },
): { promise: Promise<DocCreated>; abort: () => void } {
  const clientId = crypto.randomUUID();
  const xhr = new XMLHttpRequest();
  const promise = new Promise<DocCreated>((resolve, reject) => {
    xhr.upload.onprogress = (event) => on.progress(event.loaded, event.total);
    xhr.upload.onload = on.sent;
    xhr.onload = () => {
      let body: unknown;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = undefined;
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as DocCreated);
      else reject(toApiError(xhr.status, body, { get: (name) => xhr.getResponseHeader(name) }, clientId));
    };
    xhr.onerror = () => reject(new ApiError("Cannot reach the API", 0, "network_error", clientId));
    xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));
    xhr.open("POST", `/api/v1/knowledge-bases/${encodeURIComponent(kb)}/documents`);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.setRequestHeader("X-Correlation-ID", clientId);
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
  return { promise, abort: () => xhr.abort() };
}
