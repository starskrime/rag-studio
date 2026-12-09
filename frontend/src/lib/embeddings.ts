import { apiFetch, json } from "@/lib/api";

export type LocalModelStatus = "queued" | "downloading" | "ready" | "failed" | "deleting";

export type LocalModel = {
  id: string;
  repo_id: string;
  revision: string;
  catalog_id: string;
  dimensions: number;
  max_input_tokens: number;
  license: string | null;
  size_bytes: number;
  progress_bytes: number;
  status: LocalModelStatus;
  needs_gguf: boolean;
  error: { message: string; correlation_id: string | null } | null;
  created_at: string;
  updated_at: string;
  variants: { id: string; knowledge_base_id: string; knowledge_base: string; revision: number }[];
};

export type ModelPreview = {
  repo_id: string;
  revision: string;
  catalog_id: string;
  dimensions: number;
  max_input_tokens: number;
  size_bytes: number;
  license: string | null;
  license_needs_accept: boolean;
  gated: boolean;
};

export const localModelsKey = ["local-models"] as const;

export const listLocalModels = () => apiFetch<LocalModel[]>("/embeddings/models");

/** Reads the model card and config from the Hub; writes nothing. */
export const previewLocalModel = (repo_id: string) => apiFetch<ModelPreview>("/embeddings/models", json("POST", { repo_id }));

export const downloadLocalModel = (body: { repo_id: string; revision: string; accept_license: boolean }) =>
  apiFetch<LocalModel>("/embeddings/models/download", json("POST", body));

/** Which downloaded models the llama.cpp router serves now. */
export type RuntimeStatus = { reachable: boolean; catalog_ids: string[]; needs_gguf: string[] };
export const getRuntime = () => apiFetch<RuntimeStatus>("/embeddings/runtime");

export const deleteLocalModel = (id: string) => apiFetch<void>(`/embeddings/models/${id}`, { method: "DELETE" });

/** The reason Download is disabled for a preview, or null when it may start. */
export function downloadBlocker(preview: ModelPreview, accepted: boolean, tokenConfigured: boolean): string | null {
  if (preview.gated && !tokenConfigured) return "This repository is gated: set HF_TOKEN in .env, restart the stack, and accept its terms on huggingface.co.";
  if (preview.license_needs_accept && !accepted) return `The license is ${preview.license ?? "not stated"}: accept it to download.`;
  return null;
}

/** A user-hosted OpenAI-compatible embedding server; the key is write-only (key_set only). */
export type EmbeddingConnection = {
  name: string;
  base_url: string;
  model: string;
  dimensions: number;
  max_input_tokens: number;
  created_at: string;
  key_set: boolean;
  variants: LocalModel["variants"];
};

export const connectionsKey = ["embedding-connections"] as const;

export const listConnections = () => apiFetch<EmbeddingConnection[]>("/embeddings/connections");

/** The server probes the URL first, so a bad connection fails here with an actionable message. */
export const addConnection = (body: { name: string; base_url: string; model: string; api_key: string }) =>
  apiFetch<EmbeddingConnection>("/embeddings/connections", json("POST", body));

export const testConnection = (name: string) => apiFetch<{ dimensions: number }>(`/embeddings/connections/${name}/test`, { method: "POST" });

export const deleteConnection = (name: string) => apiFetch<void>(`/embeddings/connections/${name}`, { method: "DELETE" });
