// Purpose: the run view shows the partition stage's real counts and its element list, against real Unstructured (no mocks).
// Needs a stack with RAG_TEST_STAGES off (`API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`); the fake stage would override the real one.
import { expect, test } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const html = "<html><body><h1>Counts</h1><p>Body text.</p><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table></body></html>";
const documents = [
  { name: "plain.txt", mimeType: "text/plain", buffer: Buffer.from("Title line\n\nFirst paragraph of the document.\n\nSecond paragraph.") },
  { name: "page.html", mimeType: "text/html", buffer: Buffer.from(html) },
];

for (const file of documents) {
  test(`partition counts and element list for ${file.name}`, async ({ page, request }) => {
    const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-partition-${Date.now().toString(36)}` } })).json()) as { id: string };
    try {
      const up = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file } });
      expect(up.status()).toBe(202);
      const { run_id } = (await up.json()) as { run_id: string };
      await page.goto(`/pipeline?run=${run_id}`);
      await waitForRun(request, run_id, "completed", 120_000);

      const stages = (await (await request.get(`/api/v1/pipeline-runs/${run_id}/stages`)).json()) as { stage: string; counts: Record<string, number> }[];
      const counts = stages.find((row) => row.stage === "partition")!.counts;
      for (const [label, key] of [["Elements", "elements"], ["Images", "images"], ["Tables", "tables"]] as const) {
        await expect(page.locator("p", { hasText: new RegExp(`^${label}$`) }).locator("xpath=following-sibling::p[1]")).toHaveText(String(counts[key]));
      }
      await page.getByRole("button", { name: /Partition/ }).click();
      const detail = page.getByRole("region", { name: "Element inspector" });
      await expect(detail.getByText("Formulas", { exact: true })).toBeVisible();
      await expect(detail.getByText("Uncertain", { exact: true })).toBeVisible();

      const response = await request.get(`/api/v1/pipeline-runs/${run_id}/elements`);
      expect(response.status()).toBe(200);
      expect(((await response.json()) as { total: number }).total).toBe(counts.elements);
      await expect(page.getByRole("region", { name: "Partition output" }).locator("li")).toHaveCount(counts.elements);
      await noHorizontalOverflow(page);
    } finally {
      await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
    }
  });
}
