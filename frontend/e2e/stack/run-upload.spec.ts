// Purpose: the wizard's file-drop first phase against the real stack: upload several files into a chosen knowledge base, then one run per file.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { cleanUp, nextSteps, noHorizontalOverflow } from "./runs";

test.describe.configure({ mode: "serial" });

let kbId = "";
let kbName = "";
test.beforeEach(async ({ request }) => {
  kbName = `e2e-upload-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  kbId = ((await (await request.post("/api/v1/knowledge-bases", { data: { name: kbName } })).json()) as { id: string }).id;
});
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
});

const text = (name: string, body: string) => ({ name, mimeType: "text/plain", buffer: Buffer.from(body) });
const documents = async (request: APIRequestContext) =>
  ((await (await request.get(`/api/v1/knowledge-bases/${kbId}/documents`)).json()) as { items: { id: string }[] }).items;
const runCount = async (request: APIRequestContext, docId: string) =>
  ((await (await request.get(`/api/v1/documents/${docId}/runs`)).json()) as { total: number }).total;

// Purpose: two files and a chosen knowledge base go through the three phases; the upload starts no run, so each document gets exactly the one run the user started.
test("upload two files through the phases", async ({ page, request }) => {
  await page.goto("/pipeline?new=1");
  await expect(page.getByRole("heading", { name: "1. Files" })).toBeVisible();
  await expect(page.getByLabel("Document", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Document version")).toHaveCount(0);
  await page.getByLabel("Choose files").setInputFiles([text("alpha.txt", "alpha document body\n".repeat(20)), text("beta.txt", "beta document body\n".repeat(20))]);
  await expect(page.getByRole("list", { name: "Selected files" }).getByRole("listitem")).toHaveCount(2);
  // The page opens on the first knowledge base, so the target is preselected.
  await expect(page.getByRole("button", { name: "Upload and continue" })).toBeEnabled();
  await page.getByLabel("Target knowledge base").selectOption({ label: kbName });
  await page.getByRole("button", { name: "Upload and continue" }).click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeVisible();
  const docs = await documents(request);
  expect(docs).toHaveLength(2);
  for (const doc of docs) expect(await runCount(request, doc.id)).toBe(0);
  await nextSteps(page, 3);
  await expect(page.getByRole("button", { name: "Start run" })).toBeEnabled();
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByRole("link", { name: "Open run" })).toHaveCount(2);
  for (const doc of docs) expect(await runCount(request, doc.id)).toBe(1);
});

// Purpose: uploading the same bytes again reuses the existing document instead of creating a second one.
test("duplicate file is reused", async ({ page, request }) => {
  const file = text("same.txt", "the same bytes twice\n".repeat(20));
  await page.goto(`/pipeline?kb=${kbId}&new=1`);
  await page.getByLabel("Choose files").setInputFiles(file);
  await page.getByRole("button", { name: "Upload and continue" }).click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeVisible();
  await page.getByRole("button", { name: "Files" }).click();
  await page.getByRole("button", { name: "Start over" }).click();
  await page.getByLabel("Choose files").setInputFiles(file);
  await page.getByRole("button", { name: "Upload and continue" }).click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeVisible();
  await page.getByRole("button", { name: "Files" }).click();
  await expect(page.getByText("Already in this knowledge base")).toBeVisible();
  expect(await documents(request)).toHaveLength(1);
});

// Purpose: an unsupported file shows its error inline and keeps Upload and continue disabled until it is removed.
test("invalid file shows its error and blocks Continue", async ({ page }) => {
  await page.goto(`/pipeline?kb=${kbId}&new=1`);
  await page.getByLabel("Choose files").setInputFiles({ name: "tool.exe", mimeType: "application/octet-stream", buffer: Buffer.from("x") });
  await expect(page.getByRole("alert").filter({ hasText: "Unsupported file type" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Upload and continue" })).toBeDisabled();
  await page.getByRole("button", { name: "Remove tool.exe" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Unsupported file type" })).toHaveCount(0);
});

// Purpose: a failed upload shows its error with the correlation ID and Retry, keeps the knowledge base fixed once a file is in, and the flow continues after Retry.
test("failed upload can be retried", async ({ page, request }) => {
  let posts = 0;
  await page.route(/\/knowledge-bases\/[^/]+\/documents(\?|$)/, (route) => {
    if (route.request().method() !== "POST" || ++posts !== 2) return route.fallback();
    return route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ error: { code: "internal_error", message: "Upload failed", correlation_id: "e2e-corr-1" } }) });
  });
  await page.goto(`/pipeline?kb=${kbId}&new=1`);
  await page.getByLabel("Choose files").setInputFiles([text("one.txt", "first body\n".repeat(20)), text("two.txt", "second body\n".repeat(20))]);
  await page.getByRole("button", { name: "Upload and continue" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "correlation ID e2e-corr-1" })).toBeVisible();
  await expect(page.getByLabel("Target knowledge base")).toBeDisabled();
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeVisible();
  expect(await documents(request)).toHaveLength(2);
});

// Purpose: phase 1 has no horizontal page overflow, empty or with files, at the project's viewport (1440 and 390).
test("phase 1 has no horizontal overflow", async ({ page }) => {
  await page.goto(`/pipeline?kb=${kbId}&new=1`);
  await noHorizontalOverflow(page);
  await page.getByLabel("Choose files").setInputFiles([text("a-rather-long-file-name-for-the-narrow-layout.txt", "x".repeat(50)), text("b.txt", "y".repeat(50))]);
  await expect(page.getByRole("list", { name: "Selected files" }).getByRole("listitem")).toHaveCount(2);
  await noHorizontalOverflow(page);
});
