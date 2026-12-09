// Purpose: real-stack test of the Connections section; connects to the stack's own llama.cpp router /v1 (a model downloaded in the app), no OpenAI key.
import { expect, test } from "@playwright/test";

const NAME = "e2e-router";

test("adds, tests and deletes a connection to an OpenAI-compatible server", async ({ page, request }) => {
  // A row left by an earlier failed run would block the add, so start clean.
  await request.delete(`/api/v1/embeddings/connections/${NAME}`);
  const runtime = (await (await request.get("/api/v1/embeddings/runtime")).json()) as { catalog_ids: string[] };
  expect(runtime.catalog_ids[0], "download a model in the app").toBeTruthy();
  // The router id is the model folder name: hf:<org>/<name>@<sha7> -> <org>--<name>@<sha7>.
  const routerId = runtime.catalog_ids[0].slice(3).replace("/", "--");

  await page.goto("/embeddings");
  const section = page.getByRole("region", { name: "Connections" });
  await section.getByRole("button", { name: "Add connection" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Connect an embedding server" });
  await dialog.getByLabel("Name", { exact: true }).fill(NAME);
  await dialog.getByLabel("Base URL").fill("http://embeddings:80/v1");
  await dialog.getByLabel("Model name").fill(routerId);
  await dialog.getByRole("button", { name: "Connect" }).click();
  await expect(dialog).toHaveCount(0, { timeout: 30_000 });

  const row = section.getByRole("listitem").filter({ hasText: NAME });
  await expect(row).toContainText("No key");
  await expect(row).toContainText(/\d+ dimensions/);
  await row.getByRole("button", { name: "Test connection" }).click();
  await expect(row.getByRole("status")).toContainText(/Answers with \d+ dimensions/, { timeout: 30_000 });

  await row.getByRole("button", { name: `Delete ${NAME}` }).click();
  await page.getByRole("alertdialog", { name: `Delete ${NAME}?` }).getByRole("button", { name: "Delete" }).click();
  await expect(section.getByRole("listitem").filter({ hasText: NAME })).toHaveCount(0);
});
