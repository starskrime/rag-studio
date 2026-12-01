// Purpose: the run view shows the summarize stage's real counts, failed chunk and retry, against the real stage with the fake model.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made.
import { expect, test } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const table = (cell: string) => `<table><tr><th>Metric</th><th>Value</th></tr><tr><td>${cell}</td><td>2</td></tr></table>`;
const html = `<html><body><h1>Summaries</h1><p>Plain prose that needs no model.</p>${table("accuracy")}<h1>Second</h1>${table("[fake-fail]")}</body></html>`;

type Page = { items: { ordinal: number; attempt: number; error: { code: string } | null }[]; counts: Record<string, number | null> };

test("summarize counts, failed chunk and retry", async ({ page, request }) => {
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-summarize-${Date.now().toString(36)}` } })).json()) as { id: string };
  try {
    const up = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file: { name: "tables.html", mimeType: "text/html", buffer: Buffer.from(html) } } });
    expect(up.status()).toBe(202);
    const { run_id } = (await up.json()) as { run_id: string };
    await waitForRun(request, run_id, "failed", 120_000);
    const read = async () => (await (await request.get(`/api/v1/pipeline-runs/${run_id}/search-representations?status=failed`)).json()) as Page;
    const before = await read();
    expect(before.counts.ai_completed).toBe(1);
    expect(before.counts.failed).toBe(1);

    await page.goto(`/pipeline?run=${run_id}`);
    await page.getByRole("button", { name: /Summarize/ }).click();
    const detail = page.getByRole("region", { name: "Summarize", exact: true });
    const outputs = page.getByRole("region", { name: "Summarize output" });
    const metric = (label: string) => outputs.getByText(label, { exact: true }).locator("xpath=following-sibling::p[1]");
    await expect(metric("AI processed")).toHaveText("1");
    await expect(metric("Failed")).toHaveText("1");
    await expect(metric("Skipped (text only)")).toHaveText(String(before.counts.skipped_text_only));
    await expect(metric("Cost")).toHaveText("Cost unavailable");
    await outputs.getByRole("group", { name: "Summarization filter" }).getByRole("button", { name: /^Failed/ }).click();
    await outputs.getByRole("button", { name: new RegExp(`^Chunk ${before.items[0].ordinal}`) }).click();
    await expect(detail.getByRole("alert").first()).toBeVisible();

    await page.reload();
    await page.getByRole("button", { name: /Summarize/ }).click();
    await expect(metric("Failed")).toHaveText("1");
    await noHorizontalOverflow(page);

    await detail.getByRole("button", { name: "Retry" }).first().click();
    await expect.poll(async () => (await read()).items[0].attempt, { timeout: 60_000 }).toBeGreaterThan(before.items[0].attempt);
    expect((await read()).counts.ai_completed).toBe(1);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
  }
});
