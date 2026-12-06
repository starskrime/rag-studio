// Purpose: the wizard's partitioning and chunking steps against the real worker: the sample partition, the preview built from it and the strategy switch; no mocks.
// Needs a stack with RAG_TEST_STAGES off (`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`).
import { expect, test } from "@playwright/test";
import { nextSteps, noHorizontalOverflow, waitForRun } from "../stack/runs";

const paragraphs = Array.from({ length: 12 }, (_, i) => `Paragraph ${i + 1} of the sample document, long enough to be a text element of its own.`);
const file = { name: "sample.txt", mimeType: "text/plain", buffer: Buffer.from(`Sample title\n\n${paragraphs.join("\n\n")}`) };

type Version = { id: string; revision: number; effective: { partition: Record<string, unknown> } & Record<string, unknown> };

test("strategy switch shows only that strategy's fields and refreshes the preview", async ({ page, request }) => {
  test.setTimeout(90_000);
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-chunk-${Math.random().toString(36).slice(2, 8)}` } })).json()) as { id: string };
  try {
    const up = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file } });
    expect(up.status()).toBe(202);
    const { run_id, document } = (await up.json()) as { run_id: string; document: { id: string } };
    await waitForRun(request, run_id, "completed", 120_000);

    await page.goto(`/pipeline?kb=${kb.id}&document=${document.id}`);
    await nextSteps(page, 2);
    const chunking = page.getByRole("group", { name: "Chunking" });
    const summary = page.getByText(/chunks with /);
    await expect(chunking.getByLabel(/^Max Characters/)).toBeVisible();
    await expect(chunking.getByLabel(/^Target Count/)).toHaveCount(0);
    await expect(summary).toHaveText(/chunks with title/);
    const titleCount = await summary.locator("strong").innerText();

    await chunking.getByLabel(/^Strategy/).selectOption("count");
    await expect(chunking.getByLabel(/^Target Count/)).toBeVisible();
    await expect(chunking.getByLabel(/^Max Characters/)).toHaveCount(0);
    await chunking.getByLabel(/^Target Count/).fill("3");
    await chunking.getByLabel(/^Overlap/).fill("1");
    await expect(summary).toHaveText(/chunks with count/);
    const countChunks = await summary.locator("strong").innerText();
    expect(Number(countChunks)).toBeGreaterThan(Number(titleCount));

    await chunking.getByLabel(/^Count Unit/).selectOption("token");
    await expect(chunking.getByLabel(/^Tokenizer/)).toBeVisible();
    await chunking.getByLabel(/^Strategy/).selectOption("recursive");
    await expect(chunking.getByLabel(/^Chunk Size/)).toBeVisible();
    await expect(chunking.getByLabel(/^Tokenizer/)).toHaveCount(0);
    await chunking.getByLabel(/^Chunk Size/).fill("200");
    await chunking.getByLabel(/^Chunk Overlap/).fill("0");
    await expect(summary).toHaveText(/chunks with recursive/);
    await expect(summary.locator("strong")).not.toHaveText(titleCount);

    await expect(page.getByRole("img", { name: /Chunk size histogram/ })).toBeVisible();
    await page.getByText("Histogram as a table").click();
    await expect(page.getByRole("table", { name: /Chunks per size range/ })).toBeVisible();
    await expect(page.getByText(/Visuals 0: 0 attached, 0 standalone, 0 dropped/)).toBeVisible();
    await noHorizontalOverflow(page);

    const previewed = await summary.locator("strong").innerText();
    await nextSteps(page, 2);
    await page.getByRole("button", { name: "Start run" }).click();
    await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}(&kb=[^&]+)?$/);
    const runId = new URL(page.url()).searchParams.get("run")!;
    await waitForRun(request, runId, "completed", 120_000);
    const stages = (await (await request.get(`/api/v1/pipeline-runs/${runId}/stages`)).json()) as { stage: string; counts: Record<string, unknown> }[];
    expect(String(stages.find((row) => row.stage === "chunk")!.counts.chunks)).toBe(previewed);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
  }
});

/** A small PDF with `pages` text pages, built here so no PDF is committed; pymupdf repairs the missing xref. */
const pdf = (pages: number) => {
  const page = (i: number) => `${i + 4} 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents ${i + 4 + pages} 0 R/Resources<</Font<</F1 3 0 R>>>>>>endobj\n`;
  const content = (i: number) => {
    const text = `BT /F1 14 Tf 72 700 Td (Page ${i + 1} sample paragraph of the generated test document.) Tj ET`;
    return `${i + 4 + pages} 0 obj<</Length ${text.length}>>stream\n${text}\nendstream endobj\n`;
  };
  const each = Array.from({ length: pages }, (_, i) => i);
  return Buffer.from(
    `%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[${each.map((i) => `${i + 4} 0 R`).join(" ")}]/Count ${pages}>>endobj\n3 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n` +
      each.map(page).join("") + each.map(content).join("") + "trailer<</Root 1 0 R>>\n%%EOF",
  );
};

async function uploadInWizard(page: import("@playwright/test").Page, request: import("@playwright/test").APIRequestContext, upload: { name: string; mimeType: string; buffer: Buffer }) {
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-sample-${Math.random().toString(36).slice(2, 8)}` } })).json()) as { id: string };
  await page.goto(`/pipeline?kb=${kb.id}&new=1`);
  await page.getByLabel("Choose files").setInputFiles(upload);
  await page.getByRole("button", { name: "Upload and continue" }).click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeVisible();
  return kb.id;
}

// Purpose: an uploaded TXT is really partitioned by the worker: the step shows counts and element rows, and Chunking previews that sample.
test("a TXT upload shows its sample partition and the chunk preview built from it", async ({ page, request }) => {
  test.setTimeout(90_000);
  const kbId = await uploadInWizard(page, request, file);
  try {
    const output = page.getByRole("region", { name: "Partition output" });
    await expect(output.getByText(/elements from the whole file/)).toBeVisible({ timeout: 60_000 });
    await expect(output.getByRole("list", { name: "First elements" }).getByRole("listitem").first()).toContainText("Sample title");
    await expect(output.getByRole("list", { name: "Elements by category" })).toBeVisible();
    await noHorizontalOverflow(page);
    await nextSteps(page, 1);
    await expect(page.getByText(/Preview of a sample: the whole file/)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/chunks with /)).toBeVisible();
    await expect(page.getByText("Preview needs a partition")).toHaveCount(0);
    await noHorizontalOverflow(page);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kbId}`);
  }
});

// Purpose: a 3-page PDF is sampled on pages 1-2 only, the preview says so, and changing a partition field starts a new sample.
test("a 3-page PDF samples pages 1-2 and a changed partition field re-samples", async ({ page, request }) => {
  test.setTimeout(240_000);
  const kbId = await uploadInWizard(page, request, { name: "three.pdf", mimeType: "application/pdf", buffer: pdf(3) });
  try {
    await expect(page.getByText(/Partitioning the first 2 pages/)).toBeVisible();
    const output = page.getByRole("region", { name: "Partition output" });
    await expect(output.getByText(/elements from pages 1-2 of 3/)).toBeVisible({ timeout: 180_000 });
    await expect(output.getByRole("list", { name: "First elements" }).getByRole("listitem").first()).toContainText("sample paragraph");
    await noHorizontalOverflow(page);

    const started = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/partition-samples"));
    await page.getByRole("group", { name: "Partitioning" }).getByLabel(/^Render Dpi/).fill("150");
    expect(JSON.parse((await started).postData() ?? "{}").partition.render_dpi).toBe(150);
    await expect(output.getByText(/elements from pages 1-2 of 3/)).toBeVisible({ timeout: 180_000 });

    await nextSteps(page, 1);
    await expect(page.getByText(/Preview of a sample: pages 1-2 of 3/)).toBeVisible({ timeout: 30_000 });
    await noHorizontalOverflow(page);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kbId}`);
  }
});
