import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { apiFetch, json, toQuery } from "@/lib/api";
import type { Status } from "@/components/status-badge";
import { nextDelay } from "@/lib/explorer";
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
  cost_ceiling_usd: number | null;
  max_llm_calls: number | null;
  acknowledge_unknown_cost: boolean;
};
export type MatrixLaunch = { runs: { run_id: string | null; action: MatrixAction }[] };

export const RESULT_STATUSES = ["pending", "running", "succeeded", "failed", "cancelled"] as const;
export type ResultStatus = (typeof RESULT_STATUSES)[number];
/** A result row's StatusBadge state. */
export const RESULT_BADGE: Record<ResultStatus, Status> = { pending: "pending", running: "running", succeeded: "completed", failed: "failed", cancelled: "cancelled" };
export type Counts = Record<ResultStatus, number>;
/** Mirror backend/app/experiments/run.py: queued and running accept no new run; the retryable ones accept `retry_failed`. */
export const ACTIVE_STATUSES: ExperimentStatus[] = ["queued", "running"];
export const RETRYABLE_STATUSES: ExperimentStatus[] = ["completed_with_failures", "failed", "cancelled"];
export const TERMINAL_STATUSES: ExperimentStatus[] = ["completed", "completed_with_failures", "cancelled", "budget_stopped", "failed"];

export const VARIANT_FIELDS = ["index_variant_id", "retrieval_config_version_id", "query_rewrite_prompt_version_id", "answer_prompt_version_id", "generation_config_version_id"] as const;
export type VariantField = (typeof VARIANT_FIELDS)[number];
export const FIELD_LABELS: Record<VariantField, string> = {
  index_variant_id: "Index variant",
  retrieval_config_version_id: "Retrieval config",
  query_rewrite_prompt_version_id: "Query-rewrite prompt",
  answer_prompt_version_id: "Answer prompt",
  generation_config_version_id: "Generation config",
};
export type VariantInput = { label?: string | null } & Record<VariantField, string | null>;
export type ExperimentInput = {
  name: string;
  dataset_version_id: string;
  repetitions: number;
  case_concurrency: number;
  include_followups: boolean;
  cost_ceiling_usd: number | null;
  max_llm_calls: number;
  judge: { prompt_version_id: string; config_version_id: string };
  matrix:
    | { mode: "explicit"; variants: VariantInput[] }
    | { mode: "one_factor" | "cartesian"; base: VariantInput; factors: Partial<Record<VariantField, (string | null)[]>> };
};
export type PlanVariant = { position: number; label: string; factors: Record<string, string | null> } & Record<VariantField, string | null>;
export type ExperimentPlan = {
  variants: PlanVariant[];
  cases: number;
  omitted_followups: string[];
  planned_results: number;
  planned_llm_calls: number;
  judge_calls_planned: number;
  estimated_cost_usd: number | null;
  cost_unavailable_reason: string | null;
  cost_basis: string;
};
export type ExperimentVariantRow = { id: string; label: string; position: number; index_variant_id: string; factors: Record<string, string | null>; counts: Counts };
export type EvaluationRunRow = { id: string; experiment_variant_id: string; repetition: number; status: string; started_at: string | null; finished_at: string | null; counts: Counts };
export type FailedResult = { experiment_variant_id: string; repetition: number; case_id: string; error_code: string | null; error_message: string | null; attempt: number };
export type ExperimentDetail = Experiment & {
  manifest: Record<string, unknown>;
  manifest_hash: string;
  source_manifest_hash: string;
  case_concurrency: number;
  include_followups: boolean;
  cancel_requested: boolean;
  error: { code?: string; message?: string } | null;
  counts: Counts;
  variants: ExperimentVariantRow[];
  evaluation_runs: EvaluationRunRow[];
  failed_results: FailedResult[];
  cost_so_far: number | null;
  budget: { max_llm_calls: number; llm_calls: number; cost_ceiling_usd: number | null };
};
export type ResultRow = {
  id: string;
  experiment_variant_id: string;
  repetition: number;
  case_id: string;
  status: ResultStatus;
  attempt: number;
  attempts: Record<string, unknown>[];
  question_sent: string | null;
  history_sent: unknown[] | null;
  rewritten_query: string | null;
  answer: string | null;
  candidates: unknown[] | null;
  selected_sources: unknown[] | null;
  citations: unknown;
  trace_ref: unknown;
  usage: unknown;
  total_ms: number | null;
  cost_usd: string | null;
  error_code: string | null;
  error_message: string | null;
};
/** Payload of the `progress` event: per-status counts of all rows, spend so far (cost as a decimal string). */
export type ProgressPayload = Counts & { cost_usd: string | null; llm_calls: number };

export const experimentKeys = {
  all: ["experiments"] as const,
  list: (params: { status?: string; datasetVersionId?: string; offset: number }) => ["experiments", "list", params] as const,
  detail: (id: string) => ["experiments", "detail", id] as const,
  results: (id: string) => ["experiments", "results", id] as const,
};

export const listExperiments = (params: { status?: string; datasetVersionId?: string; limit: number; offset: number }) =>
  apiFetch<Page<Experiment>>(
    `/experiments?${toQuery({ status: params.status, dataset_version_id: params.datasetVersionId, limit: params.limit, offset: params.offset })}`,
  );

const experimentPath = (id: string) => `/experiments/${encodeURIComponent(id)}`;
export const previewExperiment = (input: ExperimentInput) => apiFetch<ExperimentPlan>("/experiments?dry_run=true", json("POST", input));
export function createExperiment(input: ExperimentInput, idempotencyKey: string) {
  const init = json("POST", input);
  return apiFetch<ExperimentDetail>("/experiments", { ...init, headers: { ...(init.headers as Record<string, string>), "Idempotency-Key": idempotencyKey } });
}
export const getExperiment = (id: string) => apiFetch<ExperimentDetail>(experimentPath(id));
export const runExperiment = (id: string, retryFailed: boolean) => apiFetch<ExperimentDetail>(`${experimentPath(id)}/run?${toQuery({ retry_failed: retryFailed ? "true" : undefined })}`, { method: "POST" });
export const cancelExperiment = (id: string) => apiFetch<ExperimentDetail>(`${experimentPath(id)}/cancel`, { method: "POST" });
export const getResults = (id: string, params: { variantId?: string; status?: string; limit: number; offset: number }) =>
  apiFetch<Page<ResultRow>>(`${experimentPath(id)}/results?${toQuery({ variant_id: params.variantId, status: params.status, limit: params.limit, offset: params.offset })}`);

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

export type BuilderForm = {
  name: string;
  datasetId: string;
  datasetVersionId: string;
  repetitions: number;
  caseConcurrency: number;
  includeFollowups: boolean;
  costCeiling: string;
  maxLlmCalls: number;
  judgePromptId: string;
  judgeConfigId: string;
  mode: "explicit" | "one_factor" | "cartesian";
  base: VariantInput;
  variants: VariantInput[];
  factors: Partial<Record<VariantField, string[]>>;
  oneFactor: VariantField;
};

/** The request body from the builder inputs: only the factors of the chosen mode, "" (no rewrite prompt) as null, a blank ceiling as no ceiling. */
export function toExperimentInput(form: BuilderForm): ExperimentInput {
  const orNull = (value: string | null) => value || null;
  const variant = (v: VariantInput): VariantInput => ({ ...v, label: v.label || null, ...Object.fromEntries(VARIANT_FIELDS.map((f) => [f, orNull(v[f])])) });
  const names = form.mode === "one_factor" ? [form.oneFactor] : VARIANT_FIELDS.filter((f) => (form.factors[f] ?? []).length > 0);
  return {
    name: form.name,
    dataset_version_id: form.datasetVersionId,
    repetitions: form.repetitions,
    case_concurrency: form.caseConcurrency,
    include_followups: form.includeFollowups,
    cost_ceiling_usd: form.costCeiling.trim() === "" ? null : Number(form.costCeiling),
    max_llm_calls: form.maxLlmCalls,
    judge: { prompt_version_id: form.judgePromptId, config_version_id: form.judgeConfigId },
    matrix:
      form.mode === "explicit"
        ? { mode: "explicit", variants: form.variants.map(variant) }
        : { mode: form.mode, base: variant(form.base), factors: Object.fromEntries(names.map((f) => [f, (form.factors[f] ?? []).map(orNull)])) },
  };
}

/** Folds a `progress` payload into the cached detail; per-variant counts and rows arrive with the refetch on `case_completed`. */
export function applyProgress(detail: ExperimentDetail, payload: ProgressPayload): ExperimentDetail {
  const counts = Object.fromEntries(RESULT_STATUSES.map((status) => [status, payload[status]])) as Counts;
  return { ...detail, counts, cost_so_far: payload.cost_usd === null ? null : Number(payload.cost_usd), budget: { ...detail.budget, llm_calls: payload.llm_calls } };
}

const STREAM_EVENTS = ["experiment_status", "progress", "case_completed", "completed", "budget_stopped", "error"];

/**
 * Live progress while `active`: `progress` is folded into the cached detail, every other event refetches (the API stays the truth).
 * Same reconnect rules as useRunStream: native EventSource retries by itself, a CLOSED one is reopened with a jittered backoff, every open refetches once.
 */
export function useExperimentStream(id: string, active: boolean, setLive: (live: boolean) => void) {
  const queryClient = useQueryClient();
  useEffect(() => {
    if (!active) return;
    let source: EventSource;
    let timer: ReturnType<typeof setTimeout>;
    let attempt = 0;
    const refetch = () => {
      void queryClient.invalidateQueries({ queryKey: experimentKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: experimentKeys.results(id) });
    };
    const onEvent = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as { type: string; payload: ProgressPayload };
      if (event.type === "progress") queryClient.setQueryData<ExperimentDetail>(experimentKeys.detail(id), (detail) => detail && applyProgress(detail, event.payload));
      else refetch();
    };
    const open = () => {
      source = new EventSource(`/api/v1${experimentPath(id)}/events`);
      for (const type of STREAM_EVENTS) source.addEventListener(type, onEvent as EventListener);
      source.onopen = () => {
        attempt = 0;
        setLive(true);
        refetch();
      };
      source.onerror = () => {
        setLive(false);
        if (source.readyState === EventSource.CLOSED) timer = setTimeout(open, nextDelay(attempt++, Math.random()));
      };
    };
    open();
    return () => {
      clearTimeout(timer);
      source.close();
      setLive(false);
    };
  }, [id, active, queryClient, setLive]);
}
