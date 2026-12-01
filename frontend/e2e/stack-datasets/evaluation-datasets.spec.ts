// Purpose: evaluation datasets against the real stack (T16): import (with the error table), edit and save as a new version, history diff, read-only old revision, no horizontal overflow, at 1440/1024/390.
// Needs the compose stack on API_PORT/WEB_PORT (no model key: T16 makes no AI call). Every run creates its own uniquely named datasets and deletes nothing: datasets cannot be deleted.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { noHorizontalOverflow } from "../stack/runs";

const SHA = "a".repeat(64);
const HEADER = "case_id,question,expected_answer,answer_criteria,modality,category,difficulty,answerable,evidence_document_sha256,evidence_page";
const row = (id: string, question: string, extra = "text,facts,easy,true") => `${id},${question},An answer.,,${extra},${SHA},1`;
const csv = (...rows: string[]) => ({ name: "cases.csv", mimeType: "text/csv", buffer: Buffer.from([HEADER, ...rows].join("\n") + "\n") });

const unique = (page: Page, label: string) => `e2e-${label}-${page.viewportSize()!.width}-${Date.now().toString(36)}`;

async function createDataset(request: APIRequestContext, name: string) {
  const cases = ["e1", "e2"].map((id) => ({
    case_id: id,
    question: `Question ${id}?`,
    expected_answer: "An answer.",
    answer_criteria: [],
    evidence_anchors: [{ document_sha256: SHA, page: 1 }],
    modality: "text",
    category: "facts",
    difficulty: "easy",
    answerable: true,
  }));
  const response = await request.post("/api/v1/evaluation-datasets", {
    data: { name, source_manifest: [{ document_sha256: SHA, filename: "paper.pdf" }], rubric: {}, cases },
  });
  expect(response.status()).toBe(201);
  return ((await response.json()) as { dataset: { id: string } }).dataset.id;
}

// Below 1280 the case editor is a drawer (768-1279) that covers the page, so close it before using the rest of the page.
const closeEditor = async (page: Page) => {
  if (page.viewportSize()!.width >= 768 && page.viewportSize()!.width < 1280) {
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
};

test("an empty list offers the bundled dataset, which opens", async ({ page, request }) => {
  const total = ((await (await request.get("/api/v1/evaluation-datasets?include_archived=true")).json()) as { total: number }).total;
  test.skip(total > 0, "the stack already has datasets, and datasets cannot be deleted");
  await page.goto("/evaluations");
  await page.getByRole("button", { name: "Import bundled Transformer dataset" }).click();
  await expect(page).toHaveURL(/\/evaluations\/[^/]+$/);
  await expect(page.getByText("Transformer", { exact: false }).first()).toBeVisible();
});

test("a bad CSV shows a keyboard-reachable error table, a fixed one imports and opens the dataset", async ({ page }) => {
  const name = unique(page, "csv");
  await page.goto("/evaluations");
  await noHorizontalOverflow(page);
  await page.getByRole("button", { name: "Import dataset" }).click();
  const dialog = page.getByRole("dialog", { name: "Import dataset" });
  await dialog.getByLabel("Name (new dataset)").fill(name);
  const importButton = dialog.getByRole("button", { name: "Import", exact: true });

  await dialog.locator('input[type="file"]').setInputFiles(
    csv(row("c1", "Fine?"), row("c2", "Bad modality?", "pictures,facts,easy,true"), row("c3", "Bad difficulty?", "text,facts,tough,true"), row("c4", "Bad flag?", "text,facts,easy,maybe")),
  );
  const errors = dialog.getByLabel("Import errors");
  await expect(errors).toBeVisible();
  for (const heading of ["Row", "Field", "Message"]) await expect(errors.getByRole("columnheader", { name: heading })).toBeVisible();
  await expect(errors.getByRole("row")).toHaveCount(4); // header + three bad rows
  await expect(importButton).toBeDisabled();
  await dialog.getByLabel("Note").focus();
  await page.keyboard.press("Tab");
  await expect(errors).toBeFocused();

  // A formula-looking cell is data: it is imported and shown as text, never evaluated.
  await dialog.locator('input[type="file"]').setInputFiles(csv(row("c1", "=1+1"), row("c2", "Second?")));
  await expect(dialog.getByText("Valid: 2 cases")).toBeVisible();
  await expect(dialog.getByRole("cell", { name: "=1+1" })).toBeVisible();
  await expect(importButton).toBeEnabled();
  await importButton.click();
  await expect(page).toHaveURL(/\/evaluations\/[^/]+$/);
  await expect(page.getByRole("heading", { name: name })).toBeVisible();
  await expect(page.getByRole("cell", { name: "=1+1" })).toBeVisible();
  await noHorizontalOverflow(page);
});

test("an edit saves as a new revision, the diff marks it, and the old revision is read only", async ({ page, request }) => {
  const name = unique(page, "edit");
  const id = await createDataset(request, name);
  await page.goto("/evaluations");
  await expect(page.getByRole("link", { name })).toBeVisible();
  await noHorizontalOverflow(page);
  await page.getByRole("link", { name }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/evaluations/${id}`));
  await noHorizontalOverflow(page);

  await page.getByRole("row", { name: /e1/ }).click();
  await page.getByRole("textbox", { name: /^Question/ }).fill("Edited question e1?");
  await closeEditor(page);
  await page.getByRole("button", { name: "Save as new version" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Save as new version" });
  await dialog.getByRole("textbox").fill("reworded e1");
  await dialog.getByRole("button", { name: "Save as new version" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("r2", { exact: true }).first()).toBeVisible();
  await closeEditor(page);

  await page.getByRole("tab", { name: "History" }).click();
  await expect(page.getByRole("row", { name: /r2.*reworded e1/ })).toBeVisible();
  await page.getByRole("button", { name: "Compare r2 with previous" }).click();
  const diff = page.getByRole("region", { name: "Version comparison" });
  await expect(diff.getByText("1 changed")).toBeVisible();
  // The markers are text, so the change reads without colour.
  await expect(diff.locator("span", { hasText: /^\+$/ })).not.toHaveCount(0);
  await expect(diff.locator("span", { hasText: /^-$/ })).not.toHaveCount(0);
  await noHorizontalOverflow(page);

  await page.getByRole("button", { name: "Open r1" }).click();
  await expect(page.getByText(/Viewing revision 1 \(read only\)/)).toBeVisible();
  await page.getByRole("row", { name: /e1/ }).click();
  await expect(page.getByRole("group", { name: "Case e1" })).toHaveAttribute("disabled", "");
  await expect(page.getByRole("textbox", { name: /^Question/ })).toBeDisabled();
  await expect(page.getByRole("textbox", { name: /^Question/ })).toHaveValue("Question e1?");
  await closeEditor(page);
  await noHorizontalOverflow(page);
});
