// Purpose: experiments list states and ingestion-matrix preview/launch rendered from mocked API responses (no stack).
import { expect, test, type Page, type Route } from "@playwright/test";

const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
const page_ = <T,>(items: T[]) => ({ items, total: items.length, limit: 200, offset: 0 });
const noOverflow = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

const experiment = { id: "e1", name: "Prompt sweep", status: "completed_with_failures", dataset_version_id: "dv1", variants: 2, repetitions: 1, cases: 10, planned: 20, succeeded: 18, created_at: "2026-12-01T10:00:00Z", started_at: null, finished_at: null };

async function mockCommon(page: Page) {
  await page.route("**/api/v1/evaluation-datasets?*", (route) => ok(route, page_([])));
}

test("list shows a loading skeleton, then rows with real labels", async ({ page }) => {
  await mockCommon(page);
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/api/v1/experiments?*", async (route) => {
    await gate;
    await ok(route, { items: [experiment], total: 1, limit: 25, offset: 0 });
  });
  await page.goto("/experiments");
  await expect(page.getByLabel("Loading experiments")).toBeVisible();
  release();
  const row = page.getByRole("row", { name: /Prompt sweep/ });
  await expect(row).toContainText("Completed with failures");
  await expect(row).toContainText("18 of 20");
  await noOverflow(page);
});

test("empty list offers New experiment as the next action", async ({ page }) => {
  await mockCommon(page);
  await page.route("**/api/v1/experiments?*", (route) => ok(route, { items: [], total: 0, limit: 25, offset: 0 }));
  await page.goto("/experiments");
  await expect(page.getByText("No experiments yet")).toBeVisible();
  await expect(page.getByRole("main").getByRole("link", { name: "New experiment" })).toHaveCount(2);
  await noOverflow(page);
});

test("error state shows the correlation id and Retry recovers", async ({ page }) => {
  await mockCommon(page);
  let fail = true;
  await page.route("**/api/v1/experiments?*", (route) =>
    fail ? ok(route, { error: { code: "boom", message: "Experiments failed", correlation_id: "corr-1" } }, 500) : ok(route, { items: [experiment], total: 1, limit: 25, offset: 0 }),
  );
  await page.goto("/experiments");
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("corr-1");
  fail = false;
  await alert.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("row", { name: /Prompt sweep/ })).toBeVisible();
});

const combination = (n: number, action: string, runs: number) => ({
  search_text_prompt_version_id: `pv${n < 2 ? 1 : 2}`,
  config_version_id: `cv${n % 2 ? 1 : 2}`,
  index_variant_key: `key${n}`,
  action,
  planned_runs: runs,
  planned_multimodal_calls: 3,
  estimated_cost_usd: null,
  cost_unavailable_reason: "pricing_unavailable",
});

async function mockMatrix(page: Page, onMatrix: (route: Route, body: { dry_run: boolean; acknowledge_unknown_cost: boolean }) => Promise<void>) {
  await page.route("**/api/v1/knowledge-bases/kb1", (route) => ok(route, { id: "kb1", name: "Papers", description: null, document_count: 1, created_at: "", updated_at: "" }));
  await page.route("**/api/v1/knowledge-bases/kb1/documents?*", (route) =>
    ok(route, page_([{ id: "d1", filename: "paper.pdf", latest_version: { id: "dv1", version_number: 1, status: "ready" } }])),
  );
  await page.route("**/api/v1/prompts?*", (route) => ok(route, page_([{ id: "p1", purpose: "search_text", name: "Search A", archived_at: null }, { id: "p2", purpose: "search_text", name: "Search B", archived_at: null }])));
  await page.route("**/api/v1/prompts/p1/versions?*", (route) => ok(route, page_([{ id: "pv1", revision: 1 }])));
  await page.route("**/api/v1/prompts/p2/versions?*", (route) => ok(route, page_([{ id: "pv2", revision: 1 }])));
  await page.route("**/api/v1/config-profiles?*", (route) => ok(route, page_([{ id: "pr1", name: "Default" }])));
  await page.route("**/api/v1/config-profiles/pr1/versions?*", (route) => ok(route, page_([{ id: "cv1", revision: 1 }, { id: "cv2", revision: 2 }])));
  await page.route("**/api/v1/knowledge-bases/kb1/ingestion-matrix", (route) => onMatrix(route, route.request().postDataJSON()));
}

async function pickAndPreview(page: Page) {
  await page.goto("/experiments?tab=matrix&kb=kb1");
  for (const label of ["paper.pdf v1", "Search A r1", "Search B r1", "Default r1", "Default r2"]) await page.getByLabel(label).check();
  await page.getByRole("button", { name: "Preview plan" }).click();
}

const plan = (cost: number | null) => ({
  planned_runs: 2, combinations_total: 4, reused: 1, in_progress: 1, planned_multimodal_calls: 6, estimated_cost_usd: cost, cost_basis: "basis", cost_unavailable_reason: null,
  combinations: [combination(0, "new", 1), combination(1, "new", 1), combination(2, "reuse_ready", 0), combination(3, "reuse_in_progress", 0)],
});

test("matrix preview shows four combinations with badges and unavailable, never 0, for a null estimate", async ({ page }) => {
  await mockMatrix(page, (route) => ok(route, plan(null)));
  await pickAndPreview(page);
  await expect(page.getByRole("region", { name: "Combinations" }).getByRole("row")).toHaveCount(5);
  await expect(page.getByText("Reuse ready")).toBeVisible();
  await expect(page.getByText("Reuse in progress")).toBeVisible();
  await expect(page.getByText("Estimated cost").locator("..")).toContainText("unavailable");
  await expect(page.getByText("$0")).toHaveCount(0);
  await noOverflow(page);
});

test("launch is disabled while pending and a cost_unknown plan sends acknowledge_unknown_cost", async ({ page }) => {
  let release = () => {};
  const gate = new Promise<void>((resolve) => (release = resolve));
  let launched: { acknowledge_unknown_cost: boolean } | null = null;
  await mockMatrix(page, async (route, body) => {
    if (body.dry_run) return ok(route, plan(null));
    launched = body;
    await gate;
    return ok(route, { runs: [{ run_id: "run-1", action: "new" }] }, 202);
  });
  await pickAndPreview(page);
  const launch = page.getByRole("button", { name: "Launch" });
  await expect(launch).toBeDisabled();
  await page.getByLabel("The cost cannot be estimated; launch anyway").check();
  await launch.click();
  await expect(launch).toBeDisabled();
  release();
  await expect(page).toHaveURL(/\/pipeline\?.*run=run-1/);
  expect(launched).toMatchObject({ acknowledge_unknown_cost: true });
});

test("the cost ceiling and max LLM calls inputs are sent with the plan and a budget_exceeded refusal is shown", async ({ page }) => {
  let sent: Record<string, unknown> | null = null;
  await mockMatrix(page, async (route, body) => {
    sent = body;
    if (body.dry_run) return ok(route, plan(0.5));
    return ok(route, { error: { code: "budget_exceeded", message: "The plan exceeds the given limit: max_llm_calls.", correlation_id: "corr-2" } }, 422);
  });
  await page.goto("/experiments?tab=matrix&kb=kb1");
  for (const label of ["paper.pdf v1", "Search A r1", "Default r1"]) await page.getByLabel(label).check();
  await page.getByLabel("Cost ceiling (USD, optional)").fill("0.25");
  await page.getByLabel("Max LLM calls (optional)").fill("3");
  await page.getByRole("button", { name: "Preview plan" }).click();
  await expect(page.getByRole("region", { name: "Combinations" })).toBeVisible();
  expect(sent).toMatchObject({ cost_ceiling_usd: 0.25, max_llm_calls: 3 });
  await page.getByRole("button", { name: "Launch" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("exceeds the given limit");
});
