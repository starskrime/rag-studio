// Shared mocked API bodies for the results page specs (hand-written test data, not measurements).
import type { Route } from "@playwright/test";

export const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
export const metric = (value: number | null, extra: Record<string, unknown> = {}) => ({ value, n: 4, denominator: 4, kind: "deterministic", unavailable_reason: value === null ? "no_applicable_cases" : null, ...extra });
export const variant = (id: string, label: string, mrr: number | null, recall: number | null, diagnostic = false) => ({
  variant_id: id, label, blind_label: "Variant A", position: 0, diagnostic, k_primary: 5,
  config_hashes: { ingestion: "aaaaaaaa11", retrieval: "bbbbbbbb22", generation: "cccccccc33", judge: "dddddddd44" },
  counts: { planned: 4, succeeded: 4, failed: 0, not_run: 0 },
  metrics: {
    recall_at_k: { "5": metric(recall) }, mrr: metric(mrr, mrr === null ? {} : { min: 0.4, max: 0.6 }), citation_validity: metric(1), evidence_accuracy: metric(0.5), correct_abstention: metric(null), false_abstention: metric(0),
    latency_p50: metric(900), latency_p95: metric(1500), tokens: { prompt: metric(1200), completion: metric(300) },
    cost: { query: metric(0.0123), judge: { ...metric(null), kind: "judge", unavailable_reason: "judge_not_run" }, ingestion: metric(0.002) },
    failure_rate: metric(0), judge: { correctness: { ...metric(null), kind: "judge", unavailable_reason: "judge_not_run" }, faithfulness: { ...metric(null), kind: "judge", unavailable_reason: "judge_not_run" } },
  },
});
export const aggregate = {
  experiment_id: "e1", methodology: { metrics_version: 1, evidence_min_bbox_overlap: 0.5, low_n: 5, ks: [1, 3, 5] },
  judge: { model: "gpt-judge", prompt: { version_id: "pv1", hash: "h" }, planned: 8, pending: 0, running: 0, succeeded: 0, failed: 0, active: false, stopped_reason: null },
  fake_provider: false,
  variants: [variant("va", "Dense", 0.5, null), variant("vb", "Hybrid", 0.8, 0.75), variant("vc", "Raw text", 0.2, 0.25, true)],
};
export const detail = (status = "completed") => ({
  id: "e1", name: "Prompt sweep", status, dataset_version_id: "dv1", repetitions: 1, variants: aggregate.variants.map((v) => ({ id: v.variant_id, label: v.label, position: 0, factors: {}, counts: {} })),
  manifest: {}, counts: {}, planned: 12, evaluation_runs: [], failed_results: [], error: null, budget: {},
});

