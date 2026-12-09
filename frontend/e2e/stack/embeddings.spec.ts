// Purpose: real-stack test of the Embeddings page; downloads a ~37 MB GGUF model from the Hugging Face Hub, so it needs network.
import { expect, test } from "@playwright/test";

const REPO = "CompendiumLabs/bge-small-en-v1.5-gguf";
type Row = { id: string; repo_id: string; status: string };

test("adds, previews, downloads to ready and deletes a real local model", async ({ page, request }) => {
  test.setTimeout(300_000);
  const rows = async () => (await (await request.get("/api/v1/embeddings/models")).json()) as Row[];
  // A row left by an earlier failed run would block the add, so start clean.
  for (const row of (await rows()).filter((r) => r.repo_id === REPO)) await request.delete(`/api/v1/embeddings/models/${row.id}`);

  await page.goto("/embeddings");
  await page.getByRole("button", { name: "Add model" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Repository").fill(REPO);
  await dialog.getByRole("button", { name: "Preview" }).click();
  await expect(dialog.getByText("read at download", { exact: true })).toBeVisible({ timeout: 30_000 });
  await dialog.getByRole("button", { name: "Download" }).click();

  const main = page.getByRole("main");
  await expect(main.getByText(REPO)).toBeVisible();
  await expect.poll(async () => (await rows()).find((r) => r.repo_id === REPO)?.status, { timeout: 240_000, intervals: [2_000] }).toBe("ready");
  await expect(main.getByRole("progressbar", { name: `Download of ${REPO}` })).toHaveCount(0);

  await main.getByRole("button", { name: `Delete ${REPO}` }).click();
  await page.getByRole("alertdialog", { name: `Delete ${REPO}?` }).getByRole("button", { name: "Delete" }).click();
  // The empty state suggests this same repo id, so check the row control, not the text.
  await expect(main.getByRole("button", { name: `Delete ${REPO}` })).toHaveCount(0, { timeout: 30_000 });
  await expect(main.getByRole("heading", { name: "No local models yet" })).toBeVisible();
  expect((await rows()).some((r) => r.repo_id === REPO)).toBe(false);
});
