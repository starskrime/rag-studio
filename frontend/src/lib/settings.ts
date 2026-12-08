import { apiFetch } from "@/lib/api";

export type SettingsStatus = {
  credentials: {
    openai_api_key: { configured: boolean };
    hf_token: { configured: boolean };
  };
  models: { id: string; kind: string; available: boolean | null; capabilities: string[]; verified: boolean }[];
  limits: { max_upload_mb: number; max_pdf_pages: number; max_concurrency: number; max_render_dpi: number };
  storage: { db_bytes: number; artifacts_bytes: number; free_bytes: number };
  local_embeddings: { reachable: boolean; model_id: string | null };
};

export const getSettingsStatus = () => apiFetch<SettingsStatus>("/settings/status");
