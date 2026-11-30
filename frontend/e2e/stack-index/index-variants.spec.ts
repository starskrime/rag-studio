// Purpose: the index variants screen lists, selects for chat and purges real variants (AC14), against the real embed and index stages with the fake models.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const doc = (title: string) =>
  `<html><body><h1>${title}</h1><p>Plain prose of ${title}.</p><table><tr><th>Metric</th><th>Value</th></tr><tr><td>${title}</td><td>2</td></tr></table></body></html>`;

async function upload(request: APIRequestContext, kb: string, name: string) {
  const up = await request.post(`/api/v1/knowledge-bases/${kb}/documents`, { multipart: { file: { name, mimeType: "text/html", buffer: Buffer.from(doc(name)) } } });
  expect(up.status()).toBe(202);
  await waitForRun(request, ((await up.json()) as { run_id: string }).run_id, "completed", 120_000);
}

test.setTimeout(240_000);
test("index variants: list, select for chat, purge, empty and error states", async ({ page, request }) => {
  const kb = (await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-index-${Date.now().toString(36)}` } })).json()) as { id: string };
  try {
    const url = `/documents/index-variants?kb=${kb.id}`;
    await page.goto(url);
    await expect(page.getByText("No index variants yet")).toBeVisible();
    await expect(page.getByRole("link", { name: "Upload a document" })).toBeVisible();

    await upload(request, kb.id, "first.html");
    await page.goto(url);
    const rows = page.locator("tbody tr");
    await expect(rows).toHaveCount(1);
    await expect(rows.first()).toContainText("ready");
    await expect(rows.first()).toContainText("fake-embedding");
    await expect(rows.first()).toContainText("1536");
    await expect(rows.first()).toContainText("cosine");
    await expect(rows.first()).toContainText("(estimated)");
    await expect(rows.first().getByText("Chat", { exact: true })).toBeVisible();
    const records = Number((await rows.first().locator("td").nth(5).textContent())?.trim());
    expect(records).toBeGreaterThan(0);

    await rows.first().getByRole("button", { name: "v1" }).click();
    const detail = page.getByRole("heading", { name: /Version v1/ }).locator("xpath=ancestor::div[2]");
    await expect(detail.getByText(`${records}`, { exact: true }).first()).toBeVisible();
    await expect(detail.getByText("Chroma count").locator("xpath=following-sibling::dd")).toHaveText(String(records));
    await expect(detail.getByText("Estimated with tiktoken, not provider usage")).toBeVisible();

    await upload(request, kb.id, "second.html");
    await page.reload();
    await expect(rows).toHaveCount(2, { timeout: 30_000 });
    await expect(rows.first().getByText("Chat", { exact: true })).toBeVisible();
    await expect(rows.nth(1).getByText("Chat", { exact: true })).toHaveCount(0);

    await rows.nth(1).getByRole("button", { name: "v1" }).click();
    await page.getByRole("button", { name: "Select for chat" }).click();
    await expect(page.getByRole("status")).toHaveText("Version v1 is now used by chat");
    await expect(rows.nth(1).getByText("Chat", { exact: true })).toBeVisible();
    await expect(rows.first().getByText("Chat", { exact: true })).toHaveCount(0);

    const name = (await page.getByText("Collection").locator("xpath=following-sibling::dd").textContent())!.trim();
    await page.getByRole("button", { name: "Purge" }).click();
    const dialog = page.getByRole("alertdialog");
    const confirm = dialog.getByRole("button", { name: "Purge" });
    await expect(confirm).toBeDisabled();
    await dialog.getByRole("checkbox").check();
    await expect(confirm).toBeDisabled();
    await dialog.getByLabel(/Type/).fill("idx_wrong");
    await expect(confirm).toBeDisabled();
    await dialog.getByLabel(/Type/).fill(name);
    await expect(confirm).toBeEnabled();
    await confirm.click();
    await expect(dialog).toHaveCount(0);
    await expect(rows.nth(1)).toContainText("purged");
    await expect(rows.getByText("Chat", { exact: true })).toHaveCount(0);
    await noHorizontalOverflow(page);
    await page.setViewportSize({ width: 1024, height: 768 });
    await noHorizontalOverflow(page);

    let failed = false;
    await page.route(new RegExp(`/api/v1/knowledge-bases/${kb.id}/index-variants`), (route) => {
      if (failed) return route.continue();
      failed = true;
      return route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ error: { code: "boom", message: "Broken list", correlation_id: "cid-1" } }) });
    });
    await page.goto(url);
    await expect(page.getByText("Broken list")).toBeVisible();
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(rows).toHaveCount(2);
  } finally {
    await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
  }
});
