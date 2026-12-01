// Purpose: the wizard's chunking step against the real partition: strategy switch, live preview, and the 409 empty state; no mocks.
// Needs a stack with RAG_TEST_STAGES off (`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`).
import { expect, test } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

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
    await page.getByRole("button", { name: "Next" }).click();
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
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("button", { name: "Start run" }).click();
    await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}$/);
    const runId = new URL(page.url()).searchParams.get("run")!;
    await waitForRun(request, runId, "completed", 120_000);
    const stages = (await (await request.get(`/api/v1/pipeline-runs/${runId}/stages`)).json()) as { stage: string; counts: Record<string, unknown> }[];
    expect(String(stages.find((row) => row.stage === "chunk")!.counts.chunks)).toBe(previewed);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
  }
});

test("a configuration whose partition settings differ shows the preview empty state", async ({ page, request }) => {
  test.setTimeout(90_000);
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-chunk-${Math.random().toString(36).slice(2, 8)}` } })).json()) as { id: string };
  try {
    const up = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file } });
    const { run_id, document } = (await up.json()) as { run_id: string; document: { id: string } };
    await waitForRun(request, run_id, "completed", 120_000);

    const profiles = (await (await request.get("/api/v1/config-profiles")).json()) as { items: { id: string; latest_version_id: string }[] };
    const base = (await (await request.get(`/api/v1/config-versions/${profiles.items[0].latest_version_id}`)).json()) as Version;
    const name = `e2e-dpi-${Date.now().toString(36)}`;
    const created = await request.post("/api/v1/config-profiles", { data: { name, effective: { ...base.effective, partition: { ...base.effective.partition, render_dpi: 150 } } } });
    expect(created.status()).toBe(201);

    await page.goto(`/pipeline?kb=${kb.id}&document=${document.id}`);
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByLabel("Configuration profile").selectOption({ label: name });
    await page.getByRole("button", { name: "Back" }).click();
    await expect(page.getByText("Preview is available after a run partitions this document with these partition settings.", { exact: false })).toBeVisible();
    await expect(page.getByText(/chunks with /)).toHaveCount(0);
    await noHorizontalOverflow(page);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
  }
});
