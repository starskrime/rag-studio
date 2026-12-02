import { apiFetch, json, toQuery } from "@/lib/api";
import type { Box } from "@/lib/chat";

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
  /** Judge metrics only: some succeeded rows are not judged yet. */
  partial?: boolean;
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
  /** A judge run is going (started, not finished); pending rows after a budget stop are not. */
  active: boolean;
  stopped_reason: string | null;
};
export type AggregateResponse = {
  experiment_id: string;
  methodology: { metrics_version: number | string; evidence_min_bbox_overlap: number; low_n: number; ks: number[] };
  judge: JudgeBlock;
  /** The export's rule: RAG_FAKE_AI is on or a configured model id starts with `fake`. */
  fake_provider: boolean;
  variants: VariantResult[];
};

export type CaseCell = { variant_id: string; repetitions_succeeded: number; recall_at_k: number | null; reciprocal_rank: number | null; correctness: number | null; faithfulness: number | null; abstained: boolean | null; failed: number };
export type CaseGridRow = { case_id: string; position: number; question: string; modality: string; category: string; answerable: boolean; cells: CaseCell[] };
export type CasePage = { items: CaseGridRow[]; total: number; page: number; page_size: number };

export type Score = { score: number; source: "judge" | "human" };
export type Review = { id: string; judgment_id: string; correctness: number | null; faithfulness: number | null; note: string; created_at: string };
export type JudgeOutput = { criteria_met: boolean[]; correctness: number; faithfulness: number; unsupported_claims: string[]; abstained: boolean; rationale: string };
export type Judgment = {
  id: string;
  status: "pending" | "running" | "succeeded" | "failed";
  prompt_version_id: string;
  requested_model: string;
  returned_model: string | null;
  output: { parsed: JudgeOutput | null; raw_text: string | null } | null;
  usage: Record<string, number> | null;
  cost_usd: string | null;
  error_code: string | null;
  error_message: string | null;
  scores: { abstained: boolean; cost_usd: string | null; correctness: Score; faithfulness: Score } | null;
  reviews: Review[];
};
export type DrillCandidate = { rank: number; chunk_id: string; distance: number; hit: boolean | null; match_basis: string | null };
export type DrillCitation =
  | { valid: true; source_id: string; chunk_id: string; document_id: string | null; filename: string; pages: number[]; marker_spans: [number, number][]; bbox_frac: Box[] | null }
  | { valid: false; source_id: string; code: string; marker_spans: [number, number][] };
export type Repetition = {
  repetition: number;
  status: string;
  attempt: number;
  error: { code: string; message: string } | null;
  answer: string | null;
  candidates: DrillCandidate[];
  citations: DrillCitation[];
  judgments: Judgment[];
  usage: unknown;
  cost_usd: string | null;
  total_ms: number | null;
};
export type DrillVariant = { variant_id: string; label: string; blind_label: string; snapshot_ids: { ingestion: string; retrieval: string; generation: string; judge: string }; repetitions: Repetition[] };
export type Drilldown = {
  experiment_id: string;
  case: { case_id: string; question: string; expected_answer: string; answer_criteria: string[]; evidence_anchors: Record<string, unknown>[]; modality: string; category: string; answerable: boolean };
  variants: DrillVariant[];
};
export type ReviewDraft = { correctness?: number; faithfulness?: number; note: string };

export const FILTER_KEYS = ["modality", "category", "answerable", "question_id", "variant_id"] as const;
export type Filters = Partial<Record<(typeof FILTER_KEYS)[number], string>>;

export const resultsKeys = {
  aggregate: (id: string, filters: Filters) => ["experiments", "aggregate", id, filters] as const,
  cases: (id: string, filters: Filters, page: number, size: number) => ["experiments", "cases", id, filters, page, size] as const,
  drilldown: (id: string, caseId: string) => ["experiments", "drilldown", id, caseId] as const,
};

const path = (id: string) => `/experiments/${encodeURIComponent(id)}`;
export const getAggregate = (id: string, filters: Filters) => apiFetch<AggregateResponse>(`${path(id)}/results?${toQuery({ view: "aggregate", ...filters })}`);
export const getCases = (id: string, filters: Filters, page: number, pageSize: number) => apiFetch<CasePage>(`${path(id)}/results?${toQuery({ view: "cases", ...filters, page, page_size: pageSize })}`);
export const getDrilldown = (id: string, caseId: string) => apiFetch<Drilldown>(`${path(id)}/results/cases/${encodeURIComponent(caseId)}`);
export const postReview = (judgmentId: string, payload: Partial<Pick<Review, "correctness" | "faithfulness" | "note">>) =>
  apiFetch<{ review: Review; scores: Judgment["scores"] }>(`/judgments/${encodeURIComponent(judgmentId)}/reviews`, json("POST", payload));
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

/** Blind labels hide the variant name from the reviewer until Reveal; the API returns both. */
export const shownLabel = (v: { label: string; blind_label: string }, reveal: boolean) => (reveal ? v.label : v.blind_label);

/** Only what the reviewer touched is sent: an untouched score stays out, an empty note stays out. */
export function reviewPayload({ correctness, faithfulness, note }: ReviewDraft) {
  const trimmed = note.trim();
  return { ...(correctness !== undefined && { correctness }), ...(faithfulness !== undefined && { faithfulness }), ...(trimmed && { note: trimmed }) };
}

/** Nested config as dotted keys; arrays and scalars are leaves. */
function flatten(value: unknown, prefix = ""): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return { [prefix]: value };
  return Object.assign({}, ...Object.entries(value).map(([k, v]) => flatten(v, prefix ? `${prefix}.${k}` : k)));
}

/** Changed, added and removed keys of two effective configs; identical configs give an empty list. */
export function configDiff(a: unknown, b: unknown): { key: string; before: unknown; after: unknown }[] {
  const [x, y] = [flatten(a), flatten(b)];
  return [...new Set([...Object.keys(x), ...Object.keys(y)])].sort().flatMap((key) => (JSON.stringify(x[key]) === JSON.stringify(y[key]) ? [] : [{ key, before: x[key], after: y[key] }]));
}
