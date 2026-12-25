import { statuses } from "@/components/status-badge";
import { apiFetch, toQuery } from "@/lib/api";
import type { Run, RunStage, StageProgress } from "@/lib/runs";

export type Snapshot = { id: string; kind: string; canonical: unknown; hash: string; created_at: string };
export type RunHistory = { items: Run[]; total: number; limit: number; offset: number };

export const getSnapshot = (id: string) => apiFetch<Snapshot>(`/snapshots/${encodeURIComponent(id)}`);
export const getRunHistory = (documentId: string) => apiFetch<RunHistory>(`/documents/${encodeURIComponent(documentId)}/runs?limit=50`);
export const getKbRunHistory = (kbId: string, offset: number, limit: number) =>
  apiFetch<RunHistory>(`/knowledge-bases/${encodeURIComponent(kbId)}/runs?${toQuery({ limit, offset })}`);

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

/** Seconds with one decimal under a minute, else whole minutes and seconds. */
export function formatDuration(ms: number) {
  const seconds = Math.round(ms / 1000);
  return seconds < 60 ? `${(ms / 1000).toFixed(1)} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

/**
 * The tile sub-line: `done/total` only when the stage (or, while running, its live stream progress) reports both, else the attempt while retrying,
 * else its duration, else the whole seconds since a running stage started (`now`), else its status text. Never a percentage.
 */
export function stageLine(row: RunStage, live?: StageProgress, now = Date.now()) {
  const { done, total } = (row.status === "running" && live) || row.counts || {};
  if (typeof done === "number" && typeof total === "number") return `${done}/${total}`;
  if (row.status === "retrying") return `Attempt ${row.attempt}`;
  if (row.duration_ms !== null) return formatDuration(row.duration_ms);
  if (row.status === "running" && row.started_at) return `${Math.max(0, Math.floor((now - Date.parse(row.started_at)) / 1000))} s`;
  return statuses[row.status].text;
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
    cost: number | null;
    currency: string | null;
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

/** A page-fraction box on a PDF page: `frac` is [x0, y0, x1, y1] in 0..1 of the page size. */
export type PdfBox = { id: string; page: number; frac: number[]; label?: string; selected?: boolean };

/** CSS percentages for a box so the overlay follows the page at any zoom; values clamp to the page. */
export function boxStyle([x0, y0, x1, y1]: number[]) {
  const pct = (v: number) => `${Math.min(100, Math.max(0, v * 100))}%`;
  return { left: pct(x0), top: pct(y0), width: pct(Math.min(x1, 1) - Math.max(x0, 0)), height: pct(Math.min(y1, 1) - Math.max(y0, 0)) };
}
