// Purpose: the pipeline explorer, chunk inspector and overview against the real stages with the fake models (AC1-AC14), at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { compose } from "../stack/compose";
import { waitForRun } from "../stack/runs";

const xss = "<img src=x onerror=window.__pwned=1>";
const html = `<html><body><h1>Report</h1><p>Plain prose that needs no model.</p><p>${xss.replace("<", "&lt;").replace(">", "&gt;")}</p><table><tr><th>Metric</th><th>Value</th></tr><tr><td>accuracy</td><td>2</td></tr></table></body></html>`;
const pdf = readFileSync(resolve(__dirname, "../../../backend/tests/fixtures/tiny.pdf"));

type Stage = { stage: string; counts: Record<string, number> | null };
type Chunk = { chunk_id: string; modalities: string[]; preview: string };
type Seed = { kbId: string; htmlRun: string; pdfRun: string; pdfDoc: string };

const seed = {} as Seed;
const get = async <T>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
const chunksOf = async (request: APIRequestContext, run: string) => (await get<{ items: Chunk[]; total: number }>(request, `/pipeline-runs/${run}/chunks`)).items;
const tableChunk = async (request: APIRequestContext) => (await chunksOf(request, seed.htmlRun)).find((c) => c.modalities.includes("table"))!;
const textChunk = async (request: APIRequestContext) => (await chunksOf(request, seed.htmlRun)).find((c) => c.preview.includes("onerror"))!;

// Screenshots for T20; Playwright empties test-results at the start of each run, so the explorer projects run last in one go.
const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/screenshots/${name}-${page.viewportSize()!.width}.png` });
// Below 1280 the two panes are tabs; open the one that holds what the step needs.
const openPane = async (page: Page, name: "Output" | "Source") => {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const tab = page.getByRole("tab", { name, exact: true });
  if (await tab.isVisible()) await tab.click();
};
const noOverflow = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  seed.kbId = ((await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-explorer-${id}` } })).json()) as { id: string }).id;
  const upload = async (name: string, mimeType: string, buffer: Buffer) => {
    const response = await request.post(`/api/v1/knowledge-bases/${seed.kbId}/documents`, { multipart: { file: { name, mimeType, buffer } } });
    expect(response.status()).toBe(202);
    const body = (await response.json()) as { run_id: string; document: { id: string } };
    await waitForRun(request, body.run_id, "completed", 150_000);
    return body;
  };
  seed.htmlRun = (await upload("report.html", "text/html", Buffer.from(html))).run_id;
  const tiny = await upload("tiny.pdf", "application/pdf", pdf);
  seed.pdfRun = tiny.run_id;
  seed.pdfDoc = tiny.document.id;
  await request.dispose();
});

test.afterAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  await request.delete(`/api/v1/knowledge-bases/${seed.kbId}`);
  await request.dispose();
});

test("run selection and metric cards equal API counts", async ({ page, request }) => {
  await page.goto(`/runs/${seed.htmlRun}`);
  await expect(page).toHaveURL(new RegExp(`/pipeline\\?run=${seed.htmlRun}(&kb=[^&]+)?$`));
  const stages = await get<Stage[]>(request, `/pipeline-runs/${seed.htmlRun}/stages`);
  const count = (stage: string, key: string) => String(stages.find((s) => s.stage === stage)!.counts![key]);
  const metric = (label: string) => page.getByText(label, { exact: true }).locator("xpath=following-sibling::p[1]");
  await expect(metric("Elements")).toHaveText(count("partition", "elements"));
  await expect(metric("Chunks")).toHaveText(count("chunk", "chunks"));
  await expect(metric("Images")).toHaveText(count("partition", "images"));
  await expect(metric("Tables")).toHaveText(count("partition", "tables"));
  await expect(page.locator('[data-slot="stage-timeline"] [data-status="completed"]')).toHaveCount(stages.length);
  await shot(page, "explorer");
});

test("stage drilldown: click every stage, modality filter, reload restores URL", async ({ page, request }) => {
  await page.goto(`/pipeline?run=${seed.htmlRun}`);
  const names = (await get<Stage[]>(request, `/pipeline-runs/${seed.htmlRun}/stages`)).map((s) => s.stage);
  for (const stage of names) {
    await page.locator('[data-slot="stage-timeline"] button').nth(names.indexOf(stage)).click();
    await expect(page).toHaveURL(new RegExp(`stage=${stage}`));
    await expect(page.getByRole("heading", { name: `${stage[0].toUpperCase()}${stage.slice(1).replaceAll("_", " ")} output` })).toBeVisible();
  }

  await page.locator('[data-slot="stage-timeline"] button').nth(names.indexOf("chunk")).click();
  const tables = (await get<{ total: number }>(request, `/pipeline-runs/${seed.htmlRun}/chunks?modality=table`)).total;
  await page.getByRole("group", { name: "Modality filter" }).getByRole("button", { name: "table" }).click();
  await expect(page).toHaveURL(/modality=table/);
  await expect(page.locator("main ul button")).toHaveCount(tables);
  await shot(page, "explorer-chunk-table-filter");

  await page.reload();
  await expect(page).toHaveURL(/stage=chunk.*modality=table|modality=table.*stage=chunk/);
  await expect(page.getByRole("group", { name: "Modality filter" }).getByRole("button", { name: "table" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("main ul button")).toHaveCount(tables);
  await noOverflow(page);
});

test("summarize panel counts equal stage counts and text-only is skipped success", async ({ page, request }) => {
  const reps = await get<{ counts: Record<string, number> }>(request, `/pipeline-runs/${seed.htmlRun}/search-representations`);
  await page.goto(`/pipeline?run=${seed.htmlRun}&stage=summarize`);
  const metric = (label: string) => page.getByText(label, { exact: true }).locator("xpath=following-sibling::p[1]");
  await expect(metric("Skipped (text only)")).toHaveText(String(reps.counts.skipped_text_only));
  await expect(metric("AI processed")).toHaveText(String(reps.counts.ai_completed));
  expect(reps.counts.skipped_text_only).toBeGreaterThan(0);
  await page.getByRole("group", { name: "Summarization filter" }).getByRole("button", { name: /^Skipped/ }).click();
  await expect(page.getByText("Skipped (text-only)").first()).toBeVisible();
  await expect(page.getByText("Failed", { exact: true }).locator("xpath=following-sibling::p[1]")).toHaveText("0");
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
});

test("chunk inspector eight tabs", async ({ page, request }) => {
  const table = await tableChunk(request);
  await page.goto(`/chunks/${table.chunk_id}?run=${seed.htmlRun}`);
  const panel = page.getByRole("tabpanel");
  const tab = async (name: string, tabParam: string) => {
    await page.getByRole("tab", { name, exact: true }).click();
    await expect(page).toHaveURL(tabParam === "original" ? /^(?!.*tab=)/ : new RegExp(`tab=${tabParam}`));
    return panel.filter({ visible: true });
  };
  await expect((await tab("Original", "original")).getByRole("table")).toBeVisible();
  await shot(page, "chunk-original");
  await expect((await tab("Search Text", "search-text")).getByText("AI generated")).toBeVisible();
  await shot(page, "chunk-search-text");
  await expect((await tab("AI Input", "ai-input")).getByText(/^Model /)).toBeVisible();
  await expect((await tab("AI Input", "ai-input")).locator("pre").first()).not.toBeEmpty();
  await shot(page, "chunk-ai-input");
  const output = await tab("AI Output", "ai-output");
  await expect(output.getByText("Cost", { exact: true })).toBeVisible();
  await expect(output.getByText("Duration")).toBeVisible();
  await shot(page, "chunk-ai-output");
  await expect((await tab("LangChain Document", "langchain")).getByText("page_content")).toBeVisible();
  await shot(page, "chunk-langchain");
  const embedding = await tab("Embedding", "embedding");
  await expect(embedding.getByText("1536")).toBeVisible();
  await expect(embedding.getByText("fake-embedding")).toBeVisible();
  await shot(page, "chunk-embedding");
  await expect((await tab("ChromaDB Payload", "chroma")).getByText("collection_name")).toBeVisible();
  await shot(page, "chunk-chroma");
  await expect((await tab("Provenance", "provenance")).getByText("Association", { exact: true })).toBeVisible();
  await shot(page, "chunk-provenance");

  const text = await textChunk(request);
  await page.goto(`/chunks/${text.chunk_id}?run=${seed.htmlRun}&tab=search-text`);
  await expect(page.getByText("Original text used (no AI call)")).toBeVisible();
  await page.getByRole("tab", { name: "AI Input", exact: true }).click();
  await expect(page.getByText("Skipped: no AI call")).toBeVisible();
  await expect(page.getByText("Text-only chunks use the original text for search")).toBeVisible();
  await page.reload();
  await expect(page).toHaveURL(/tab=ai-input/);
  await expect(page.getByRole("tab", { name: "AI Input", exact: true })).toHaveAttribute("aria-selected", "true");
  await shot(page, "chunk-text-only");
});

test("markup in chunk text renders as text", async ({ page, request }) => {
  const text = await textChunk(request);
  await page.goto(`/pipeline?run=${seed.htmlRun}&stage=chunk`);
  await openPane(page, "Output");
  await page.locator("main ul button", { hasText: "onerror" }).click();
  await expect(page.getByText(xss, { exact: false }).first()).toBeVisible();
  await page.goto(`/chunks/${text.chunk_id}?run=${seed.htmlRun}`);
  await expect(page.getByText(xss, { exact: false }).first()).toBeVisible();
  await expect(page.locator("img[src='x']")).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
});

test("pdf boxes at two zoom levels", async ({ page, request }) => {
  const elements = await get<{ items: { element_id: string; category: string }[] }>(request, `/pipeline-runs/${seed.pdfRun}/elements`);
  const first = elements.items.find((e) => e.category === "NarrativeText")!;
  const detail = await get<{ bbox_frac: number[] }>(request, `/pipeline-runs/${seed.pdfRun}/elements/${first.element_id}`);
  expect(detail.bbox_frac).toHaveLength(4);
  await page.goto(`/pipeline?run=${seed.pdfRun}&stage=partition&item=${first.element_id}&pdf=1`);
  const pane = page.getByRole("region", { name: "Original document" });
  const box = pane.getByTestId("bbox");
  await expect(box).toHaveCount(1);
  const matches = async () => {
    const canvas = (await pane.locator("canvas").boundingBox())!;
    const rect = (await box.boundingBox())!;
    const [x0, y0, x1, y1] = detail.bbox_frac;
    expect(Math.abs(rect.x - canvas.x - x0 * canvas.width)).toBeLessThanOrEqual(1);
    expect(Math.abs(rect.y - canvas.y - y0 * canvas.height)).toBeLessThanOrEqual(1);
    expect(Math.abs(rect.width - (x1 - x0) * canvas.width)).toBeLessThanOrEqual(1);
    expect(Math.abs(rect.height - (y1 - y0) * canvas.height)).toBeLessThanOrEqual(1);
  };
  await expect(pane.getByText("100%")).toBeVisible();
  await matches();
  await shot(page, "explorer-pdf-box");
  await pane.getByRole("button", { name: "Zoom in" }).click();
  await pane.getByRole("button", { name: "Zoom in" }).click();
  await expect(pane.getByText("150%")).toBeVisible();
  await expect.poll(async () => (await pane.locator("canvas").boundingBox())!.width).toBeGreaterThan(0);
  await matches();

  const chunk = (await chunksOf(request, seed.pdfRun))[0];
  await page.goto(`/chunks/${chunk.chunk_id}?run=${seed.pdfRun}`);
  await openPane(page, "Source");
  await expect(page.getByTestId("bbox").first()).toBeVisible();
  await shot(page, "chunk-pdf-boxes");
});

test("no horizontal overflow", async ({ page, request }) => {
  const table = await tableChunk(request);
  for (const url of [`/pipeline?run=${seed.htmlRun}&stage=chunk&item=${table.chunk_id}`, `/chunks/${table.chunk_id}?run=${seed.htmlRun}`, `/overview?kb=${seed.kbId}`]) {
    await page.goto(url);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await noOverflow(page);
  }
  await shot(page, "overview");
  await page.goto(`/pipeline?run=${seed.htmlRun}&stage=chunk&item=${table.chunk_id}`);
  await shot(page, "explorer-chunk-selected");
});

test("chroma stopped: chunk loads, chroma tab unavailable", async ({ page, request }) => {
  const table = await tableChunk(request);
  compose("stop", "chroma");
  try {
    await page.goto(`/chunks/${table.chunk_id}?run=${seed.htmlRun}&tab=chroma`);
    await expect(page.getByText("ChromaDB did not answer")).toBeVisible();
    await expect(page.getByRole("tab", { name: "Original", exact: true })).toBeVisible();
    await shot(page, "chunk-chroma-unavailable");
  } finally {
    compose("start", "chroma");
  }
  await expect.poll(async () => (await request.get(`/api/v1/chunks/${table.chunk_id}`)).ok()).toBe(true);
  await expect(async () => {
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.getByText("collection_name")).toBeVisible({ timeout: 3000 });
  }).toPass({ timeout: 60_000 });
});
