// Purpose: the Overview "Recent experiments" section from mocked API responses: empty state, rows with real numbers, unavailable headlines, no overflow.
import { expect, test, type Page } from "@playwright/test";
import { noHorizontalOverflow } from "../stack/runs";
import { ok } from "./results-fixtures";

const row = (extra: Record<string, unknown>) => ({ id: "e1", name: "Prompt sweep", status: "completed", planned: 12, succeeded: 11, failed: 1, not_run: 0, judged: 9, headline: { recall_at_k: null, mrr: null, correctness: null, unavailable_reason: "multiple_variants" }, ...extra });

async function mock(page: Page, experiments: unknown[], runs = false) {
  await page.route("**/api/v1/knowledge-bases/kb1", (route) => ok(route, { id: "kb1", name: "Papers", description: null, document_count: 1, created_at: "", updated_at: "" }));
  await page.route("**/api/v1/knowledge-bases?*", (route) => ok(route, { items: [{ id: "kb1", name: "Papers", description: null, document_count: 1, created_at: "", updated_at: "" }], total: 1, limit: 50, offset: 0 }));
  await page.route("**/api/v1/overview/ingestion?*", (route) =>
    ok(route, {
      counts: { knowledge_bases: 1, documents: 1, chunks: 2, index_variants: 1 },
      runs_by_status: runs ? { completed: 1 } : {},
      recent_runs: runs ? [{ id: "r1", filename: "a.pdf", version_number: 1, status: "completed", created_at: "2026-01-01T00:00:00Z" }] : [],
      recent_failures: [],
      stage_metrics: [],
    }),
  );
  await page.route("**/api/v1/evaluation/overview", (route) => ok(route, experiments));
}

test("with no experiments the section shows an empty state linking to Experiments", async ({ page }) => {
  await mock(page, []);
  await page.goto("/overview?kb=kb1");
  const section = page.getByRole("region", { name: "Recent experiments" });
  await expect(section.getByText("No experiments yet")).toBeVisible();
  await expect(section.getByRole("link", { name: "Go to experiments" })).toHaveAttribute("href", "/experiments");
  await noHorizontalOverflow(page);
});

test("rows show the counts from the API, unavailable headlines with a reason, and link to the results page", async ({ page }) => {
  await mock(page, [row({}), row({ id: "e2", name: "Single", planned: 4, succeeded: 4, failed: 0, judged: 4, headline: { recall_at_k: 0.625, mrr: 0.5, correctness: null, unavailable_reason: null } })], true);
  await page.goto("/overview?kb=kb1");
  const section = page.getByRole("region", { name: "Recent experiments" });
  const first = section.getByRole("row", { name: /Prompt sweep/ });
  await expect(first).toContainText("11/12");
  await expect(first.locator("td[title='multiple_variants']")).toHaveCount(3);
  await expect(first.getByRole("link", { name: "Prompt sweep" })).toHaveAttribute("href", "/experiments/e1/results");
  const second = section.getByRole("row", { name: /Single/ });
  await expect(second).toContainText("62.5%");
  await expect(second).toContainText("unavailable");
  // placed below Recent runs
  const [runs, experiments] = await Promise.all([page.getByRole("region", { name: "Recent runs" }).boundingBox(), section.boundingBox()]);
  expect(experiments!.y).toBeGreaterThan(runs!.y);
  await noHorizontalOverflow(page);
});
