import { apiFetch, toQuery } from "@/lib/api";

// Mirrors backend/app/evaluation/metrics.py `metric()`; a missing value is null with a reason, never 0.
export type MetricKind = "deterministic" | "judge" | "human";
export type MetricObject = {
  value: number | null;
  n: number;
  denominator: number;
  kind: MetricKind;
  unavailable_reason: string | null;
  min?: number;
  max?: number;
  low_n?: boolean;
};
export type VariantMetrics = {
  recall_at_k: Record<string, MetricObject>;
  mrr: MetricObject;
  citation_validity: MetricObject;
  evidence_accuracy: MetricObject;
  correct_abstention: MetricObject;
  false_abstention: MetricObject;
  latency_p50: MetricObject;
  latency_p95: MetricObject;
  tokens: { prompt: MetricObject; completion: MetricObject };
  cost: { query: MetricObject; judge: MetricObject; ingestion: MetricObject };
  failure_rate: MetricObject;
  judge: { correctness: MetricObject; faithfulness: MetricObject };
};
export type VariantResult = {
  variant_id: string;
  label: string;
  blind_label: string;
  position: number;
  diagnostic: boolean;
  k_primary: number;
  config_hashes: { ingestion: string; retrieval: string; generation: string; judge: string };
  counts: { planned: number; succeeded: number; failed: number; not_run: number };
  metrics: VariantMetrics;
};
export type JudgeBlock = {
  model: string;
  prompt: { version_id: string; hash: string };
  planned: number;
  pending: number;
  running: number;
  succeeded: number;
  failed: number;
  stopped_reason: string | null;
};
export type AggregateResponse = {
  experiment_id: string;
  methodology: { metrics_version: number | string; evidence_min_bbox_overlap: number; low_n: number; ks: number[] };
  judge: JudgeBlock;
  variants: VariantResult[];
};

export const FILTER_KEYS = ["modality", "category", "answerable", "question_id", "variant_id"] as const;
export type Filters = Partial<Record<(typeof FILTER_KEYS)[number], string>>;

export const resultsKeys = { aggregate: (id: string, filters: Filters) => ["experiments", "aggregate", id, filters] as const };

const path = (id: string) => `/experiments/${encodeURIComponent(id)}`;
export const getAggregate = (id: string, filters: Filters) => apiFetch<AggregateResponse>(`${path(id)}/results?${toQuery({ view: "aggregate", ...filters })}`);
export const runJudge = (id: string) => apiFetch<JudgeBlock>(`${path(id)}/judge`, { method: "POST" });
export const exportUrl = (id: string, format: string, level: string) => `/api/v1${path(id)}/export?${toQuery({ format, level })}`;

type Fmt = "ratio" | "ms" | "usd" | "count";
/** One leaderboard and chart column; `pick` reads its metric object from a variant. */
export type Column = { key: string; label: string; fmt: Fmt; pick: (v: VariantResult) => MetricObject };
export const COLUMNS: Column[] = [
  { key: "recall_at_k", label: "Recall@K", fmt: "ratio", pick: (v) => v.metrics.recall_at_k[String(v.k_primary)] },
  { key: "mrr", label: "MRR", fmt: "ratio", pick: (v) => v.metrics.mrr },
  { key: "citation_validity", label: "Citation validity", fmt: "ratio", pick: (v) => v.metrics.citation_validity },
  { key: "evidence_accuracy", label: "Evidence acc.", fmt: "ratio", pick: (v) => v.metrics.evidence_accuracy },
  { key: "correct_abstention", label: "Correct abstention", fmt: "ratio", pick: (v) => v.metrics.correct_abstention },
  { key: "false_abstention", label: "False abstention", fmt: "ratio", pick: (v) => v.metrics.false_abstention },
  { key: "latency_p50", label: "p50", fmt: "ms", pick: (v) => v.metrics.latency_p50 },
  { key: "latency_p95", label: "p95", fmt: "ms", pick: (v) => v.metrics.latency_p95 },
  { key: "tokens", label: "Tokens", fmt: "count", pick: (v) => v.metrics.tokens.prompt },
  { key: "cost_query", label: "Query cost", fmt: "usd", pick: (v) => v.metrics.cost.query },
  { key: "cost_judge", label: "Judge cost", fmt: "usd", pick: (v) => v.metrics.cost.judge },
  { key: "cost_ingestion", label: "Ingestion cost", fmt: "usd", pick: (v) => v.metrics.cost.ingestion },
  { key: "failure_rate", label: "Failure rate", fmt: "ratio", pick: (v) => v.metrics.failure_rate },
  { key: "correctness", label: "Correctness", fmt: "ratio", pick: (v) => v.metrics.judge.correctness },
  { key: "faithfulness", label: "Faithfulness", fmt: "ratio", pick: (v) => v.metrics.judge.faithfulness },
];
const column = (key: string) => COLUMNS.find((c) => c.key === key) ?? COLUMNS[0];

/** A null value reads "unavailable" with its reason as the title; it never reads as 0. */
export function formatMetric(metric: MetricObject, fmt: Fmt): { text: string; title?: string } {
  const { value } = metric;
  if (value === null) return { text: "unavailable", title: metric.unavailable_reason ?? "no_applicable_cases" };
  if (fmt === "ratio") return { text: `${(value * 100).toFixed(1)}%` };
  if (fmt === "ms") return { text: `${Math.round(value)} ms` };
  if (fmt === "usd") return { text: `$${value.toFixed(4)}` };
  return { text: String(Math.round(value)) };
}

/** Sorted copy, ascending or descending; variants without a value always come last. */
export function sortVariants(variants: VariantResult[], key: string, order: "asc" | "desc"): VariantResult[] {
  const { pick } = column(key);
  const known = variants.filter((v) => pick(v).value !== null);
  const sign = order === "asc" ? 1 : -1;
  known.sort((a, b) => sign * (pick(a).value! - pick(b).value!));
  return [...known, ...variants.filter((v) => pick(v).value === null)];
}

/** Text alternative of the chart: every value, and the unavailable variants with their reasons. */
export function chartAlt(variants: VariantResult[], key: string): string {
  const { label, fmt, pick } = column(key);
  const part = (v: VariantResult) => {
    const { text, title } = formatMetric(pick(v), fmt);
    return title ? `${v.label}: unavailable (${title})` : `${v.label}: ${text}`;
  };
  return `Bar chart of ${label} by variant. ${variants.map(part).join("; ")}.`;
}

export const shortHash = (hash: string) => hash.slice(0, 8);
