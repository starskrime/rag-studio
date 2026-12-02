// Purpose: the results page from mocked API responses: leaderboard values, unavailable reasons, keyboard sorting with aria-sort, the chart data table, accessible chart name, no overflow, and the loading, empty and error states.
import { expect, test, type Page, type Route } from "@playwright/test";
import { noHorizontalOverflow } from "../stack/runs";

const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
const metric = (value: number | null, extra: Record<string, unknown> = {}) => ({ value, n: 4, denominator: 4, kind: "deterministic", unavailable_reason: value === null ? "no_applicable_cases" : null, ...extra });
const variant = (id: string, label: string, mrr: number | null, recall: number | null, diagnostic = false) => ({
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
const aggregate = {
  experiment_id: "e1", methodology: { metrics_version: 1, evidence_min_bbox_overlap: 0.5, low_n: 5, ks: [1, 3, 5] },
  judge: { model: "gpt-judge", prompt: { version_id: "pv1", hash: "h" }, planned: 8, pending: 0, running: 0, succeeded: 0, failed: 0, stopped_reason: null },
  variants: [variant("va", "Dense", 0.5, null), variant("vb", "Hybrid", 0.8, 0.75), variant("vc", "Raw text", 0.2, 0.25, true)],
};
const detail = (status = "completed") => ({
  id: "e1", name: "Prompt sweep", status, dataset_version_id: "dv1", repetitions: 1, variants: aggregate.variants.map((v) => ({ id: v.variant_id, label: v.label, position: 0, factors: {}, counts: {} })),
  manifest: {}, counts: {}, planned: 12, evaluation_runs: [], failed_results: [], error: null, budget: {},
});

async function mock(page: Page, status = "completed", agg: (route: Route) => Promise<void> = (route) => ok(route, aggregate)) {
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail(status)));
  await page.route("**/api/v1/experiments/e1/results?*", agg);
}

test("the leaderboard shows metric objects and an unavailable cell with its reason", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("heading", { name: "Prompt sweep" })).toBeVisible();
  const dense = page.getByRole("row", { name: /Dense/ });
  await expect(dense).toContainText("50.0%");
  await expect(dense.locator("td[title='no_applicable_cases']").first()).toBeVisible();
  await expect(page.getByText("DIAGNOSTIC: raw-text baseline")).toBeVisible();
  await expect(page.getByText("deterministic").first()).toBeVisible();
  await expect(page.getByText("judge", { exact: true }).first()).toBeVisible();
  await noHorizontalOverflow(page);
});

test("a header click and Enter on another header sort with aria-sort in the mocked order", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results");
  const mrr = page.getByRole("columnheader", { name: /MRR/ });
  await mrr.getByRole("button").click();
  await expect(mrr).toHaveAttribute("aria-sort", "ascending");
  await expect(page.locator("tbody tr").first()).toContainText("Raw text");
  const recall = page.getByRole("columnheader", { name: /Recall@K/ });
  await recall.getByRole("button").focus();
  await page.keyboard.press("Enter");
  await expect(recall).toHaveAttribute("aria-sort", "ascending");
  await expect(mrr).toHaveAttribute("aria-sort", "none");
  // the variant without a value is last
  await expect(page.locator("tbody tr").last()).toContainText("Dense");
});

test("Show data table lists every variant, marks the unavailable one, and the chart has an accessible name", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results");
  await page.getByRole("combobox", { name: "Metric" }).selectOption("recall_at_k");
  await expect(page.getByRole("img", { name: /unavailable \(no_applicable_cases\)/ })).toBeVisible();
  await page.getByRole("button", { name: "Show data table" }).click();
  const table = page.getByRole("table", { name: "Recall@K by variant" });
  await expect(table.locator("tbody tr")).toHaveCount(3);
  await expect(table.getByText("unavailable (no_applicable_cases)")).toBeVisible();
});

test("loading shows a skeleton, an unfinished experiment shows the empty state, an API error shows the correlation id and retries", async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  await mock(page, "completed", async (route) => { await gate; await ok(route, aggregate); });
  await page.goto("/experiments/e1/results");
  await expect(page.getByLabel("Loading metrics")).toBeVisible();
  release();
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();

  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mock(page, "running");
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("heading", { name: "No finished experiment yet" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to experiments" })).toBeVisible();

  await page.unrouteAll({ behavior: "ignoreErrors" });
  let fail = true;
  await mock(page, "completed", (route) => (fail ? ok(route, { error: { code: "boom", message: "Metrics failed", correlation_id: "cid-1" } }, 500) : ok(route, aggregate)));
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("alert").filter({ hasText: "cid-1" })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "cid-1" })).toContainText("Metrics failed");
  fail = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
});
