// Purpose: the experiment builder (dataset, variants, settings, plan) from mocked API responses: Create needs a successful plan of the current inputs, the plan shows its numbers, one request per Create.
import { expect, test, type Page, type Route } from "@playwright/test";

const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
const page_ = <T,>(items: T[]) => ({ items, total: items.length, limit: 200, offset: 0 });
const noOverflow = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

const plan = (cost: number | null) => ({
  variants: [
    { position: 0, label: "v1", factors: {}, index_variant_id: "iv1", retrieval_config_version_id: "cv1", query_rewrite_prompt_version_id: null, answer_prompt_version_id: "av1", generation_config_version_id: "cv1" },
    { position: 1, label: "v2", factors: { answer_prompt_version_id: "av2" }, index_variant_id: "iv1", retrieval_config_version_id: "cv1", query_rewrite_prompt_version_id: null, answer_prompt_version_id: "av2", generation_config_version_id: "cv1" },
  ],
  cases: 10, omitted_followups: [], planned_results: 40, planned_llm_calls: 44, judge_calls_planned: 40, estimated_cost_usd: cost, cost_unavailable_reason: cost === null ? "pricing_unavailable" : null, cost_basis: "basis", errors: [],
});

async function mockStack(page: Page) {
  await page.route("**/api/v1/evaluation-datasets?*", (route) => ok(route, page_([{ id: "ds1", name: "Paper QA", description: "", created_at: "", archived_at: null, latest_version: { id: "dv2", revision: 2, case_count: 10 } }])));
  await page.route("**/api/v1/evaluation-datasets/ds1/versions?*", (route) => ok(route, page_([{ id: "dv2", revision: 2, case_count: 10 }, { id: "dv1", revision: 1, case_count: 8 }])));
  await page.route("**/api/v1/knowledge-bases/kb1", (route) => ok(route, { id: "kb1", name: "Papers", description: null, document_count: 1, created_at: "", updated_at: "" }));
  await page.route("**/api/v1/knowledge-bases/kb1/index-variants?*", (route) => ok(route, page_([{ id: "iv1", revision: 1, status: "ready", embedding_model: "text-embedding-3-small" }, { id: "iv2", revision: 2, status: "building", embedding_model: "x" }])));
  await page.route("**/api/v1/prompts?*", (route) => ok(route, page_([
    { id: "p1", purpose: "answer", name: "Answer A", archived_at: null },
    { id: "p2", purpose: "answer", name: "Answer B", archived_at: null },
    { id: "p3", purpose: "eval_judge", name: "Judge", archived_at: null },
  ])));
  await page.route("**/api/v1/prompts/p1/versions?*", (route) => ok(route, page_([{ id: "av1", revision: 1 }])));
  await page.route("**/api/v1/prompts/p2/versions?*", (route) => ok(route, page_([{ id: "av2", revision: 1 }])));
  await page.route("**/api/v1/prompts/p3/versions?*", (route) => ok(route, page_([{ id: "jv1", revision: 1 }])));
  await page.route("**/api/v1/config-profiles?*", (route) => ok(route, page_([{ id: "pr1", name: "default", latest_version_id: "cv1" }])));
  await page.route("**/api/v1/config-profiles/pr1/versions?*", (route) => ok(route, page_([{ id: "cv1", revision: 1, effective: { evaluation: { case_concurrency: 3, max_llm_calls: 120, budget: 2.5, prompt_version_id: "jv1" } } }])));
}

async function fillToPlan(page: Page) {
  await page.goto("/experiments/new?kb=kb1");
  await page.getByRole("combobox", { name: "Dataset" }).selectOption("ds1");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("radio", { name: "One factor" }).click();
  for (const [label, value] of [["Index variant", "iv1"], ["Retrieval config", "cv1"], ["Answer prompt", "av1"], ["Generation config", "cv1"]]) {
    await page.getByRole("combobox", { name: label, exact: true }).selectOption(value);
  }
  await page.getByRole("group", { name: "Values for Answer prompt" }).getByLabel("Answer B r1").check();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel("Name").fill("Prompt sweep");
}

test("settings start from the default profile and Create stays disabled until a plan of the current inputs exists", async ({ page }) => {
  await mockStack(page);
  await page.route("**/api/v1/experiments?dry_run=true", (route) => ok(route, plan(null)));
  await fillToPlan(page);
  await expect(page.getByLabel("Max LLM calls")).toHaveValue("120");
  await expect(page.getByLabel("Cost ceiling (USD, optional)")).toHaveValue("2.5");
  await expect(page.getByLabel("Parallel questions")).toHaveValue("3");
  await page.getByRole("button", { name: "Next" }).click();
  const create = page.getByRole("button", { name: "Create experiment" });
  await expect(create).toBeDisabled();
  await page.getByRole("button", { name: "Preview plan" }).click();
  await expect(create).toBeEnabled();
  const metrics = page.getByRole("main");
  await expect(metrics.getByText("Planned results", { exact: true }).locator("..")).toContainText("40");
  await expect(metrics.getByText("Planned LLM calls", { exact: true }).locator("..")).toContainText("44");
  await expect(metrics.getByText("Estimated cost", { exact: true }).locator("..")).toContainText("unavailable");
  await expect(page.getByRole("region", { name: "Variants" }).getByRole("listitem")).toHaveCount(2);
  await noOverflow(page);
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByLabel("Name").fill("Prompt sweep 2");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(create).toBeDisabled();
});

test("a double click on Create sends one request, with an Idempotency-Key, and opens the experiment", async ({ page }) => {
  await mockStack(page);
  await page.route("**/api/v1/experiments?dry_run=true", (route) => ok(route, plan(1.25)));
  let posts = 0;
  let key: string | undefined;
  await page.route("**/api/v1/experiments", async (route) => {
    posts += 1;
    key = route.request().headers()["idempotency-key"];
    await new Promise((resolve) => setTimeout(resolve, 300));
    await ok(route, { id: "e1", name: "Prompt sweep", status: "draft" }, 201);
  });
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, { error: { code: "stop", message: "stop", correlation_id: "c" } }, 500));
  await fillToPlan(page);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Preview plan" }).click();
  await expect(page.getByText("$1.2500")).toBeVisible();
  await page.getByRole("button", { name: "Create experiment" }).dblclick();
  await expect(page).toHaveURL(/\/experiments\/e1/);
  expect(posts).toBe(1);
  expect(key).toBeTruthy();
});

test("a 422 shows its code, message and failing variant details and keeps Create disabled", async ({ page }) => {
  await mockStack(page);
  await page.route("**/api/v1/experiments?dry_run=true", (route) =>
    ok(route, { error: { code: "variant_not_ready", message: "Index variant iv2 is building.", correlation_id: "corr-9", details: { index_variant_id: "iv2", status: "building" } } }, 422),
  );
  await fillToPlan(page);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Preview plan" }).click();
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("Index variant iv2 is building.");
  await expect(page.getByText("variant_not_ready")).toBeVisible();
  await expect(page.getByText(/"index_variant_id":"iv2"/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Create experiment" })).toBeDisabled();
});

test("the builder has no horizontal overflow on its variants step", async ({ page }) => {
  await mockStack(page);
  await fillToPlan(page);
  await page.getByRole("button", { name: "Variants" }).click();
  await noOverflow(page);
});
