// Shared by the run specs: a throwaway KB with one uploaded document, whose upload auto-starts a run.
import { expect, type APIRequestContext } from "@playwright/test";
import { setStage } from "./compose";

type Uploaded = { document: { id: string; filename: string }; version: { id: string }; run_id: string };

const pdf = Buffer.from(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R/Size 4>>\n%%EOF",
);

export const runStatus = async (request: APIRequestContext, runId: string) =>
  ((await (await request.get(`/api/v1/pipeline-runs/${runId}`)).json()) as { status: string }).status;

export const waitForRun = (request: APIRequestContext, runId: string, status: string, timeout = 30_000) =>
  expect.poll(() => runStatus(request, runId), { timeout }).toBe(status);

/** Creates a KB (named with a per-run id) and uploads one PDF; `controls` are applied before the upload starts its run. */
export async function uploadDocument(request: APIRequestContext, controls: Parameters<typeof setStage>[1] = null) {
  setStage("chunk", controls);
  const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-runs-${id}` } })).json()) as { id: string };
  const response = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file: { name: `run-${id}.pdf`, mimeType: "application/pdf", buffer: pdf } } });
  expect(response.status()).toBe(202);
  return { kbId: kb.id, ...((await response.json()) as Uploaded) };
}

export async function cleanUp(request: APIRequestContext, kbId: string) {
  setStage("chunk", null);
  await request.delete(`/api/v1/knowledge-bases/${kbId}`);
}

export const noHorizontalOverflow = (page: import("@playwright/test").Page) =>
  expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

/** Click the wizard's Next button `count` times. */
export async function nextSteps(page: import("@playwright/test").Page, count: number) {
  for (let i = 0; i < count; i++) await page.getByRole("button", { name: "Next" }).click();
}
