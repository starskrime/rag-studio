import { apiFetch, toQuery } from "@/lib/api";
import type { VariantStatus } from "@/lib/index-variants";

export const MODALITY_FILTERS = ["text_only", "image", "table", "formula"] as const;
export const REPRESENTATIONS = ["original_text", "ai_search_text"] as const;
export type VectorFilters = { modality?: string; document_id?: string; page?: string; representation_type?: string };

export type VectorVariant = {
  id: string;
  status: VariantStatus;
  collection_name: string;
  embedding_model: string;
  dimensions: number;
  distance_metric: string;
  record_count: number;
  configuration: Record<string, unknown>;
};
export type VectorItem = { id: string; chunk_id: string; document: string; metadata: Record<string, unknown>; dimensions: number; chunk_url: string };
export type VectorPage = { variant: VectorVariant | null; items: VectorItem[]; total: number | null; has_more: boolean; limit: number; offset: number };
export type VectorRecord = VectorItem & {
  vector: number[];
  vector_norm: number;
  lineage: Record<string, unknown> & { ingestion_snapshot_id: string; run_id: string };
};

const base = (kb: string) => `/knowledge-bases/${encodeURIComponent(kb)}/vectors`;

export const listVectors = (kb: string, params: VectorFilters & { variant_id?: string; limit: number; offset: number }) =>
  apiFetch<VectorPage>(`${base(kb)}?${toQuery(params)}`);

export const getVectorRecord = (kb: string, id: string, variantId: string) =>
  apiFetch<VectorRecord>(`${base(kb)}/${encodeURIComponent(id)}?${toQuery({ variant_id: variantId })}`);

/** The modalities a record's metadata flags, as words (a text-only record has `text_only`). */
export const modalitiesOf = (metadata: Record<string, unknown>) =>
  MODALITY_FILTERS.filter((m) => (m === "text_only" ? metadata.text_only : metadata[`has_${m}`]) === true);
