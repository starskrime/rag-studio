import { apiFetch, toQuery } from "@/lib/api";
import { PAGE_SIZE } from "@/lib/stage-lists";

export type SummarizeCounts = {
  total: number;
  skipped_text_only: number;
  skipped_empty: number;
  skipped_diagnostic: number;
  ai_completed: number;
  cache_hits: number;
  failed: number;
  input_tokens: number;
  output_tokens: number;
  /** null when no model call had a price for its model. */
  cost: number | null;
  duration_ms: number;
};
export type RepresentationItem = {
  chunk_id: string;
  ordinal: number;
  status: "completed" | "skipped" | "failed";
  skip_reason: string | null;
  original_excerpt: string;
  search_excerpt: string | null;
  cache_hit: boolean;
  attempt: number;
  error: { code: string; message: string } | null;
};
export type RepresentationPage = { items: RepresentationItem[]; total: number; limit: number; offset: number; counts: SummarizeCounts };

export const getSearchRepresentations = (runId: string, status?: RepresentationItem["status"], offset = 0) =>
  apiFetch<RepresentationPage>(`/pipeline-runs/${encodeURIComponent(runId)}/search-representations?${toQuery({ limit: PAGE_SIZE, offset, status })}`);
