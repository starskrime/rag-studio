import type { QueryClient } from "@tanstack/react-query";
import { apiFetch, json, toQuery } from "@/lib/api";

export type VariantStatus = "building" | "ready" | "failed" | "purged";
export type Variant = {
  id: string;
  revision: number;
  status: VariantStatus;
  diagnostic: boolean;
  embedding_model: string;
  embedding_dimensions: number;
  distance_metric: string;
  record_count: number;
  usage: { tokens_estimated?: number; reused_count?: number } | null;
  created_at: string;
  published_at: string | null;
  is_chat_selected: boolean;
};
export type VariantPage = { items: Variant[]; total: number; limit: number; offset: number };
export type VariantDetail = Variant & {
  knowledge_base_id: string;
  collection_name: string;
  source_manifest: { document_id: string; filename: string; checksum: string }[];
  validation_report: Record<string, unknown> | null;
  chroma_count: number | null;
  configuration: { space?: string } | null;
  references: { chat_selection: boolean; derived_variants: number };
};

const path = (id: string) => `/index-variants/${encodeURIComponent(id)}`;

export const listVariants = (kb: string, params: { limit?: number; offset?: number }) =>
  apiFetch<VariantPage>(`/knowledge-bases/${encodeURIComponent(kb)}/index-variants?${toQuery(params)}`);

export const getVariant = (id: string) => apiFetch<VariantDetail>(path(id));

export const selectChatVariant = (kb: string, id: string) =>
  apiFetch<{ index_variant_id: string }>(`/knowledge-bases/${encodeURIComponent(kb)}/chat-variant`, json("PUT", { index_variant_id: id }));

export const purgeVariant = (id: string, collectionName: string) =>
  apiFetch<VariantDetail>(`${path(id)}/purge`, json("POST", { acknowledge_reproducibility_loss: true, confirm_collection_name: collectionName }));

/** Every variant mutation changes the list, the open detail and the chat marker. */
export const invalidateVariants = (queryClient: QueryClient, kb: string) =>
  queryClient.invalidateQueries({ queryKey: ["index-variants", kb] });
