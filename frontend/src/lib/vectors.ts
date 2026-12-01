import { apiFetch, json, toQuery } from "@/lib/api";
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

export type SearchResult = { rank: number; record_id: string; chunk_id: string; distance: number; document: string; metadata: Record<string, unknown>; chunk_url: string };
export type SearchResponse = {
  query: string;
  metric: { name: string; semantics: string };
  top_k: number;
  results: SearchResult[];
  embedding: { tokens_estimated: number; estimated: boolean };
  latency_ms: { embed: number; search: number; total: number };
};
export type ProjectionPoint = { id: string; chunk_id: string; x: number; y: number; modality: string; document_id: string };
export type Projection = { label: string; n_points: number; truncated: boolean; explained_variance_ratio: number[]; note: string | null; points: ProjectionPoint[] };

export const TOP_K = 8;

/** Raw nearest-neighbour search of one variant: distances come straight from Chroma. */
export const searchVectors = (kb: string, variantId: string, query: string, filters: VectorFilters) =>
  apiFetch<SearchResponse>(
    "/retrieval/search",
    json("POST", {
      knowledge_base_id: kb,
      index_variant_id: variantId,
      query,
      top_k: TOP_K,
      mode: "raw",
      filters: {
        modality: filters.modality || undefined,
        document_id: filters.document_id || undefined,
        page: filters.page ? Number(filters.page) : undefined,
        representation_type: filters.representation_type || undefined,
      },
    }),
  );

export const getProjection = (kb: string, variantId: string, limit: number) =>
  apiFetch<Projection>(`${base(kb)}/projection?${toQuery({ variant_id: variantId, limit })}`);

/** The one wording of a distance column; the metric name comes from the search response. */
export const distanceLabel = (metric: string) => `Distance (${metric}, lower is closer)`;

/** Bar length as a fraction of the largest distance shown; 0 when nothing is far from the query. */
export const barWidth = (distance: number, max: number) => (max > 0 ? distance / max : 0);
