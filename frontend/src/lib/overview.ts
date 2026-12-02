import { apiFetch, toQuery } from "@/lib/api";
import type { Run } from "@/lib/runs";

export type StageMetric = { stage: string; runs: number; p50_ms: number | null; p95_ms: number | null };
export type Overview = {
  counts: { knowledge_bases: number; documents: number; chunks: number; index_variants: number };
  runs_by_status: Record<string, number>;
  recent_runs: Run[];
  recent_failures: { run_id: string; stage: string; error: Run["error"]; at: string | null }[];
  // One entry per pipeline stage in order; runs 0 and null percentiles when no completed execution reported a duration.
  stage_metrics: StageMetric[];
};

export const getOverview = (kbId: string) => apiFetch<Overview>(`/overview/ingestion?${toQuery({ knowledge_base_id: kbId })}`);

/** Milliseconds for display; a missing measurement is "unavailable", never 0. */
export const formatMs = (ms: number | null) => (ms === null ? "unavailable" : `${ms} ms`);

export type RecentExperiment = {
  id: string;
  name: string;
  status: string;
  planned: number;
  succeeded: number;
  failed: number;
  not_run: number;
  judged: number;
  // Null with `unavailable_reason` (multiple_variants) when the experiment has several variants: no variant is picked as a headline.
  headline: { recall_at_k: number | null; mrr: number | null; correctness: number | null; unavailable_reason: string | null };
};
export const getRecentExperiments = () => apiFetch<RecentExperiment[]>("/evaluation/overview");
