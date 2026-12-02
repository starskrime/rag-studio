import { apiFetch, json } from "@/lib/api";
import type { Json } from "@/lib/config";
import type { LaunchInput } from "@/lib/runs";

export type ChunkRow = {
  ordinal: number;
  status: string;
  skip_reason: string | null;
  section_title: string | null;
  section_path: string[];
  pages: number[];
  chars: number;
  tokens: number | null;
  preview: string;
  modalities: string[];
  table_html: string | null;
  association: { element_id: string; method: string; policy: string; anchor_element_ids: string[]; reason: string }[];
};
export type ChunkPreviewResult = {
  strategy: string;
  effective_params: Record<string, Json>;
  chunk_count: number;
  skipped: number;
  planned: { summarization_calls: number; embedding_inputs: number; text_tokens: number };
  distribution: { unit: string; bins: { start: number; end: number; count: number }[] };
  modality_counts: Record<string, number>;
  visual_elements: { total: number; associated: number; standalone: number; dropped: number };
  /** Element and asset ids of any kind that no chunk carries (the stage fails on any). */
  dropped: number;
  /** Where the partition came from: a run, or the sample of the first pages. */
  source: { kind: "run" | "sample"; pages_sampled: number | null; page_count: number | null };
  chunks: ChunkRow[];
  total: number;
  limit: number;
  offset: number;
};

export const PAGE = 20;

export const previewChunks = (input: LaunchInput, offset: number) =>
  apiFetch<ChunkPreviewResult>(
    "/chunk-preview",
    json("POST", { document_version_id: input.documentVersionId, config_version_id: input.configVersionId, ...input.overrides, limit: PAGE, offset }),
  );

/** One line per histogram bin, the text alternative of the bars. */
export const binLabel = (bin: { start: number; end: number }) => `${Math.round(bin.start)} to ${Math.round(bin.end)}`;
