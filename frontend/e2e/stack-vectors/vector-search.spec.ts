// Purpose: the Vector Explorer, raw similarity search and PCA scatter against real Chroma with the fake models (AC1, AC7, AC9-AC11), at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { compose } from "../stack/compose";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const page1 = `<html><body><h1>Alpha report</h1><p>Plain prose about alpha results that needs no model.</p><table><tr><th>Metric</th><th>Value</th></tr><tr><td>accuracy</td><td>2</td></tr></table></body></html>`;
const page2 = `<html><body><h1>Beta report</h1><p>Different prose about beta experiments.</p><table><tr><th>Run</th><th>Loss</th></tr><tr><td>one</td><td>3</td></tr></table></body></html>`;
const LABEL = "Illustrative 2D projection (PCA). Distances in this plot do not equal retrieval distances.";

type Item = { id: string; document: string; metadata: Record<string, unknown> };
type Listing = { variant: { id: string; record_count: number; collection_name: string }; items: Item[] };
const seed = { kbId: "", otherKb: "", variantId: "" };
const listing = async (request: APIRequestContext, query = "limit=50") => (await (await request.get(`/api/v1/knowledge-bases/${seed.kbId}/vectors?${query}`)).json()) as Listing;
const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/screenshots/${name}-${page.viewportSize()!.width}.png` });
// Below 1280 the two panes are tabs; open the one the step needs.
const openPane = async (page: Page, name: "Records" | "Inspector") => {
  const tab = page.getByRole("tab", { name, exact: true });
  if (await tab.isVisible()) await tab.click();
};
const explorer = (kb = seed.kbId) => `/vectors?kb=${kb}`;
const search = async (page: Page, text: string) => {
  await page.getByLabel("Search query").fill(text);
  await page.getByRole("button", { name: "Search", exact: true }).click();
};

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  const create = async (name: string) => ((await (await request.post("/api/v1/knowledge-bases", { data: { name } })).json()) as { id: string }).id;
  seed.kbId = await create(`e2e-vectors-${id}`);
  seed.otherKb = await create(`e2e-vectors-other-${id}`);
  for (const [name, html] of [["alpha.html", page1], ["beta.html", page2]]) {
    const response = await request.post(`/api/v1/knowledge-bases/${seed.kbId}/documents`, { multipart: { file: { name, mimeType: "text/html", buffer: Buffer.from(html) } } });
    expect(response.status()).toBe(202);
    await waitForRun(request, ((await response.json()) as { run_id: string }).run_id, "completed", 150_000);
  }
  seed.variantId = (await listing(request)).variant.id;
  await request.dispose();
});

test.afterAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  for (const kb of [seed.kbId, seed.otherKb]) await request.delete(`/api/v1/knowledge-bases/${kb}`);
  await request.dispose();
});

test("explorer lists records, filters by modality and opens the inspector and the chunk", async ({ page, request }) => {
  const { variant, items } = await listing(request);
  await page.goto(explorer());
  await expect(page.getByRole("grid", { name: "Vector records" })).toBeVisible();
  for (const text of [variant.collection_name, String(variant.record_count), "1536", "cosine"]) await expect(page.getByText(text, { exact: true }).first()).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(items.length);
  await shot(page, "vectors-table");

  await page.getByLabel("Modality").selectOption("table");
  const tableRows = (await listing(request, "limit=50&modality=table")).items.length;
  expect(tableRows).toBeLessThan(items.length);
  await expect(page.locator("tbody tr")).toHaveCount(tableRows);
  for (const row of await page.locator("tbody tr").all()) await expect(row).toContainText("table");

  await page.locator("tbody tr").first().click();
  await openPane(page, "Inspector");
  await expect(page.getByText("Vector norm")).toBeVisible();
  await expect(page.getByText("1536", { exact: true }).first()).toBeVisible();
  await page.getByRole("tab", { name: /^Vector$/i }).click();
  await expect(page.getByLabel("Raw vector values")).toBeVisible();
  await page.getByRole("tab", { name: /^Payload$/i }).click();
  await expect(page.getByText("Metadata")).toBeVisible();
  await shot(page, "vectors-inspector");
  await page.getByRole("tab", { name: /^Overview$/i }).click();
  await page.getByRole("link", { name: "Open chunk" }).click();
  await expect(page).toHaveURL(/\/chunks\/[^?]+/);
});

test("search shows distances with the metric label in ascending order", async ({ page, request }) => {
  const { items } = await listing(request);
  const target = items.find((i) => !i.document.includes("\n"))!; // the query box is a single line
  await page.goto(explorer());
  await search(page, target.document.slice(0, 3000));
  await expect(page.getByRole("columnheader", { name: "Distance (cosine, lower is closer)" })).toBeVisible();
  const distances = (await page.locator("tbody tr td:nth-child(3)").allTextContents()).map(Number);
  expect(distances.length).toBeGreaterThan(1);
  expect(distances).toEqual([...distances].sort((a, b) => a - b));
  await expect(page.locator("tbody tr").first().locator("td").nth(1)).toHaveAttribute("title", target.id);
  expect(await page.locator("table").first().innerText()).not.toMatch(/similarity|score|normalized/i);
  await expect(page).toHaveURL(/[?&]q=/);
  await shot(page, "vectors-search");
  await page.getByRole("button", { name: "Clear search" }).click();
  await expect(page.getByRole("columnheader", { name: /^Distance/ })).toHaveCount(0);
});

test("a variant of another knowledge base is not reachable", async ({ request }) => {
  const response = await request.get(`/api/v1/knowledge-bases/${seed.otherKb}/vectors?variant_id=${seed.variantId}`);
  expect(response.status()).toBe(404);
});

test("a missing API key disables search with the reason", async ({ page }) => {
  await page.route("**/api/v1/retrieval/search", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: { code: "openai_not_configured", message: "OPENAI_API_KEY is not configured.", correlation_id: "mock" } }) }));
  await page.goto(explorer());
  await search(page, "anything");
  await expect(page.getByText("Search needs an OpenAI API key.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Search", exact: true })).toBeDisabled();
});

test("scatter shows the literal label, syncs selection with the table and offers a text alternative", async ({ page, request }) => {
  await page.goto(explorer());
  await page.getByRole("tab", { name: "scatter", exact: true }).click();
  await expect(page.getByText(LABEL, { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /Scatter plot of \d+ records projected to two dimensions/ })).toBeVisible();
  await expect(page).toHaveURL(/view=scatter/);
  await shot(page, "vectors-scatter");
  await noHorizontalOverflow(page);
  await page.locator(".recharts-scatter circle").first().click({ force: true });
  await expect(page).toHaveURL(/record=/);
  await openPane(page, "Records");
  await page.getByRole("tab", { name: "table", exact: true }).click();
  await expect(page.locator('tbody tr[aria-selected="true"]')).toHaveCount(1);
  await page.getByRole("tab", { name: "scatter", exact: true }).click();
  await page.getByText("Show as table").click();
  const { items } = await listing(request);
  await expect(page.locator("details table tbody tr")).toHaveCount(items.length);
});

test("no horizontal overflow on the table, results and scatter", async ({ page }) => {
  await page.goto(explorer());
  await expect(page.getByRole("grid")).toBeVisible();
  await noHorizontalOverflow(page);
  await search(page, "alpha");
  await expect(page.getByRole("columnheader", { name: /^Distance/ })).toBeVisible();
  await noHorizontalOverflow(page);
  await page.getByRole("tab", { name: "scatter", exact: true }).click();
  await expect(page.getByText(LABEL, { exact: true })).toBeVisible();
  await noHorizontalOverflow(page);
});

test("a stopped Chroma shows an actionable error and Retry works after it starts", async ({ page, request }, testInfo) => {
  test.skip(testInfo.project.name !== "stack-vectors", "stops the shared chroma container, so only the desktop project runs it");
  compose("stop", "chroma");
  try {
    await page.goto(explorer());
    const alert = page.getByRole("alert").filter({ hasText: "Correlation ID" });
    await expect(alert).toBeVisible();
    await expect(alert.getByRole("button", { name: "Retry" })).toBeVisible();
  } finally {
    compose("start", "chroma");
  }
  await expect.poll(async () => (await request.get(`/api/v1/knowledge-bases/${seed.kbId}/vectors?limit=1`)).status(), { timeout: 60_000 }).toBe(200);
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("grid", { name: "Vector records" })).toBeVisible();
});
