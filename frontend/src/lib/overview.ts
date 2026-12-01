import { apiFetch, toQuery } from "@/lib/api";
import type { Run } from "@/lib/runs";

export type StageMetric = { stage: string; runs: number; p50_ms: number | null; p95_ms: number | null };
export type Overview = {
  counts: { knowledge_bases: number; documents: number; chunks: number; index_variants: number };
  runs_by_status: Record<string, number>;
  recent_runs: Run[];
  recent_failures: { run_id: string; stage: string; error: Run["error"]; at: string | null }[];
  // One slot per pipeline stage in order; null when no completed execution reported a duration.
  stage_metrics: (StageMetric | null)[];
};

// Same order as the backend PIPELINE_ORDER: the null slots in `stage_metrics` are named by position.
export const STAGE_ORDER = ["upload", "partition", "chunk", "classify", "summarize", "prepare_documents", "embed", "index", "validate"];

export const getOverview = (kbId: string) => apiFetch<Overview>(`/overview/ingestion?${toQuery({ knowledge_base_id: kbId })}`);

/** Milliseconds for display; a missing measurement is "unavailable", never 0. */
export const formatMs = (ms: number | null) => (ms === null ? "unavailable" : `${ms} ms`);
