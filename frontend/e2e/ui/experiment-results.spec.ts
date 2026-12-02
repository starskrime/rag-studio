// Purpose: the results page from mocked API responses: leaderboard values, unavailable reasons, keyboard sorting with aria-sort, the chart data table, accessible chart name, no overflow, and the loading, empty and error states.
import { expect, test, type Page, type Route } from "@playwright/test";
import { aggregate, detail, ok } from "./results-fixtures";
import { noHorizontalOverflow } from "../stack/runs";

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

test("the fake-provider banner shows from the aggregate flag, not from model ids", async ({ page }) => {
  await mock(page, "completed", (route) => ok(route, { ...aggregate, fake_provider: true }));
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("status").filter({ hasText: "Fake provider" })).toBeVisible();
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await mock(page);
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await expect(page.getByText("Fake provider")).toHaveCount(0);
});
