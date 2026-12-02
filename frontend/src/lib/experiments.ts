import { apiFetch, json, toQuery } from "@/lib/api";
import type { Status } from "@/components/status-badge";
import type { Page } from "@/lib/prompts";

// Statuses mirror backend/app/models.py EXPERIMENT_STATUSES.
export const EXPERIMENT_STATUSES = ["draft", "queued", "running", "completed", "completed_with_failures", "cancelled", "budget_stopped", "failed"] as const;
export type ExperimentStatus = (typeof EXPERIMENT_STATUSES)[number];

export type Experiment = {
  id: string;
  name: string;
  status: ExperimentStatus;
  dataset_version_id: string;
  variants: number;
  repetitions: number;
  cases: number;
  planned: number;
  succeeded: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type MatrixAction = "new" | "reuse_ready" | "reuse_in_progress";
export type Combination = {
  search_text_prompt_version_id: string;
  config_version_id: string;
  index_variant_key: string;
  action: MatrixAction;
  planned_runs: number;
  planned_multimodal_calls: number | null;
  estimated_cost_usd: number | null;
  cost_unavailable_reason: string | null;
};
export type MatrixPlan = {
  planned_runs: number;
  combinations_total: number;
  reused: number;
  in_progress: number;
  planned_multimodal_calls: number | null;
  estimated_cost_usd: number | null;
  cost_basis: string;
  cost_unavailable_reason: string | null;
  combinations: Combination[];
};
export type MatrixInput = {
  document_version_ids: string[];
  search_text_prompt_version_ids: string[];
  config_version_ids: string[];
  acknowledge_unknown_cost: boolean;
};
export type MatrixLaunch = { runs: { run_id: string | null; action: MatrixAction }[] };

export const experimentKeys = {
  all: ["experiments"] as const,
  list: (params: { status?: string; datasetVersionId?: string; offset: number }) => ["experiments", "list", params] as const,
};

export const listExperiments = (params: { status?: string; datasetVersionId?: string; limit: number; offset: number }) =>
  apiFetch<Page<Experiment>>(
    `/experiments?${toQuery({ status: params.status, dataset_version_id: params.datasetVersionId, limit: params.limit, offset: params.offset })}`,
  );

const matrixPath = (kb: string) => `/knowledge-bases/${encodeURIComponent(kb)}/ingestion-matrix`;
export const matrixPlan = (kb: string, input: MatrixInput) => apiFetch<MatrixPlan>(matrixPath(kb), json("POST", { ...input, dry_run: true }));
export const launchMatrix = (kb: string, input: MatrixInput) => apiFetch<MatrixLaunch>(matrixPath(kb), json("POST", { ...input, dry_run: false }));

/** The one mapping from an experiment status to a StatusBadge state and its own label. */
export function experimentStatus(status: ExperimentStatus): { status: Status; label: string } {
  const mapped: Record<ExperimentStatus, { status: Status; label: string }> = {
    draft: { status: "pending", label: "Draft" },
    queued: { status: "pending", label: "Queued" },
    running: { status: "running", label: "Running" },
    completed: { status: "completed", label: "Completed" },
    completed_with_failures: { status: "retrying", label: "Completed with failures" },
    cancelled: { status: "cancelled", label: "Cancelled" },
    budget_stopped: { status: "retrying", label: "Budget stopped" },
    failed: { status: "failed", label: "Failed" },
  };
  return mapped[status];
}

/** A null estimate is "unavailable", never 0. */
export const formatCost = (usd: number | null) => (usd === null ? "unavailable" : `$${usd.toFixed(4)}`);
