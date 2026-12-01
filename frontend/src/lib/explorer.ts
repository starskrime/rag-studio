import { statuses } from "@/components/status-badge";
import { apiFetch, toQuery } from "@/lib/api";
import type { Run, RunStage } from "@/lib/runs";

export type Snapshot = { id: string; kind: string; canonical: unknown; hash: string; created_at: string };
export type RunHistory = { items: Run[]; total: number; limit: number; offset: number };

export const getSnapshot = (id: string) => apiFetch<Snapshot>(`/snapshots/${encodeURIComponent(id)}`);
export const getRunHistory = (documentId: string) => apiFetch<RunHistory>(`/documents/${encodeURIComponent(documentId)}/runs?limit=50`);

/** The query string after applying `patch` to `search`: unrelated params stay, empty values and values equal to their default are dropped. */
export function withParams(search: string, patch: Record<string, string | undefined>, defaults: Record<string, string> = {}) {
  const params = new URLSearchParams(search);
  for (const [key, value] of Object.entries(patch)) {
    if (!value || value === defaults[key]) params.delete(key);
    else params.set(key, value);
  }
  return params.toString();
}

/** Reconnect delay in ms: exponential from 1 s, capped at 30 s, jittered into the upper half so clients spread out. */
export const nextDelay = (attempt: number, random: number) => Math.min(30_000, 1000 * 2 ** attempt) * (0.5 + random / 2);

/** The tile sub-line: `done/total` only when the stage reports both, else its duration, else its status text. Never a percentage. */
export function stageLine(row: RunStage) {
  const { done, total } = row.counts ?? {};
  if (typeof done === "number" && typeof total === "number") return `${done}/${total}`;
  return row.duration_ms === null ? statuses[row.status].text : `${(row.duration_ms / 1000).toFixed(1)} s`;
}

export const CHUNK_TABS = ["original", "search-text", "ai-input", "ai-output", "langchain", "embedding", "chroma", "provenance"] as const;
export type ChunkTab = (typeof CHUNK_TABS)[number];
export const tabFromParam = (value: string | null): ChunkTab => CHUNK_TABS.find((t) => t === value) ?? "original";

/** The first vector values as fixed-precision strings, for the embedding preview. */
export const previewValues = (vector: number[]) => vector.map((v) => v.toFixed(4));

export type Unavailable = { available: false; reason: string };
export type ChunkAsset = { asset_id: string; kind: string; page: number; bbox_frac: number[] | null; url: string };
export type ChunkEmbedding =
  | Unavailable
  | { model: string; dimensions: number; token_estimate: number | null; vector_preview: number[]; norm: number; vector?: number[] };
export type ChunkDetail = {
  chunk_id: string;
  document_id: string;
  document_version_id: string;
  knowledge_base_id: string;
  run_id: string;
  section_path: string[];
  pages: number[];
  modalities: string[] | null;
  original: { text: string; table_html: string | null; content_hash: string; assets: ChunkAsset[] };
  search: { representation_type: string; search_text: string | null; skipped: boolean; skipped_reason: string | null; status: string } | null;
  ai: {
    status: string;
    model: string | null;
    prompt_version_id: string | null;
    rendered_messages: Record<string, unknown> | null;
    input_asset_ids: string[];
    output: unknown;
    usage: Record<string, unknown> | null;
    duration_ms: number | null;
    cache_hit: boolean | null;
    error: { message?: string } | string | null;
    warnings: unknown;
  } | null;
  langchain_document: unknown;
  embedding: ChunkEmbedding;
  chroma: Unavailable | Record<string, unknown>;
  provenance: {
    source_elements: { element_id: string; category: string; page: number; bbox_frac: number[] | null; order: number; parent_id: string | null }[];
    association_method: string;
    pipeline_version: unknown;
    snapshot_id: string;
    run_id: string;
    code_revision: string | null;
  };
};

export const getChunk = (id: string, opts: { variantId?: string; includeVector?: boolean } = {}) =>
  apiFetch<ChunkDetail>(
    `/chunks/${encodeURIComponent(id)}?${toQuery({ variant_id: opts.variantId, include_vector: opts.includeVector ? "true" : undefined })}`,
  );
