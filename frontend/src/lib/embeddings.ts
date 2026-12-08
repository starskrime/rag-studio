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

/** What TEI runs now; catalog_id is null when it runs no downloaded model. */
export type RuntimeStatus = { reachable: boolean; model_id: string | null; catalog_id: string | null };
export const getRuntime = () => apiFetch<RuntimeStatus>("/embeddings/runtime");

export const deleteLocalModel = (id: string) => apiFetch<void>(`/embeddings/models/${id}`, { method: "DELETE" });

/** The reason Download is disabled for a preview, or null when it may start. */
export function downloadBlocker(preview: ModelPreview, accepted: boolean, tokenConfigured: boolean): string | null {
  if (preview.gated && !tokenConfigured) return "This repository is gated: set HF_TOKEN in .env, restart the stack, and accept its terms on huggingface.co.";
  if (preview.license_needs_accept && !accepted) return `The license is ${preview.license ?? "not stated"}: accept it to download.`;
  return null;
}
