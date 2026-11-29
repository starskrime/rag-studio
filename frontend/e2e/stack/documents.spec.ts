// Purpose: documents screen against the real compose stack on :3000; file select, inspect, upload, duplicate to new version, delete; no mocks; created KBs are removed through the API.
import { expect, test } from "@playwright/test";

type Kb = { id: string };

const pdfBytes = Buffer.from(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n" +
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R/Size 4>>\n%%EOF",
);

let kb: Kb;

test.beforeEach(async ({ request, page }) => {
  const response = await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-docs-${Date.now().toString(36)}` } });
  kb = (await response.json()) as Kb;
  await page.goto(`/documents?kb=${kb.id}`);
});

test.afterEach(async ({ request }) => {
  await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
});

test("select, inspect and upload a file; duplicate offers a new version; delete confirms", async ({ page }) => {
  await expect(page.getByText("No documents yet")).toBeVisible();
  await page.getByRole("button", { name: "Upload" }).first().click();
  const dialog = page.getByRole("dialog");
  const upload = dialog.getByRole("button", { name: "Upload", exact: true });
  await expect(upload).toBeDisabled();

  await dialog.getByLabel("Choose file").setInputFiles({ name: "notes.png", mimeType: "image/png", buffer: Buffer.from("x") });
  await expect(dialog.getByRole("alert")).toContainText("Unsupported file type");
  await expect(upload).toBeDisabled();

  await dialog.getByLabel("Choose file").setInputFiles({ name: "paper.pdf", mimeType: "application/pdf", buffer: pdfBytes });
  await expect(dialog.getByText("paper.pdf")).toBeVisible();
  await expect(dialog.getByText("PDF", { exact: true })).toBeVisible();
  await expect(upload).toBeEnabled();
  await dialog.getByRole("button", { name: "Remove" }).click();
  await expect(upload).toBeDisabled();

  await dialog.getByLabel("Choose file").setInputFiles({ name: "paper.pdf", mimeType: "application/pdf", buffer: pdfBytes });
  await upload.click();
  await expect(page.getByRole("heading", { name: "paper.pdf" })).toBeVisible();
  await expect(page.getByText("Not started")).toBeVisible();

  await page.getByRole("button", { name: "Upload" }).first().click();
  await page.getByRole("dialog").getByLabel("Choose file").setInputFiles({ name: "again.pdf", mimeType: "application/pdf", buffer: pdfBytes });
  await page.getByRole("dialog").getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("already exists");
  await page.getByRole("button", { name: "Create new version" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Version 2" })).toBeVisible();

  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("alertdialog")).toContainText("paper.pdf");
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No documents yet")).toBeVisible();
});
