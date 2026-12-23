// Purpose: a dataset made by hand in the UI, with no file: create it empty, add cases one at a time, save each as an immutable revision that survives a reload, at 1440/1024/390.
// Needs the compose stack on API_PORT/WEB_PORT, no model key. The cases are unanswerable because a fresh stack has no documents to anchor answerable ones to.
import { expect, test, type Page } from "@playwright/test";
import { noHorizontalOverflow } from "../stack/runs";

const unique = (page: Page, label: string) => `e2e-${label}-${page.viewportSize()!.width}-${Date.now().toString(36)}`;

// Below 1280 the case editor is a drawer (768-1279) that covers the page, so close it before using the rest of the page.
const closeEditor = async (page: Page) => {
  if (page.viewportSize()!.width >= 768 && page.viewportSize()!.width < 1280) {
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
};

async function addCaseAndSave(page: Page, question: string, n: number) {
  await page.getByRole("button", { name: "Add case" }).first().click();
  await expect(page).toHaveURL(new RegExp(`case=case-${n}`));
  await page.getByRole("textbox", { name: /^Question/ }).last().fill(question);
  await page.getByRole("textbox", { name: /^Expected answer/ }).last().fill("Not in the documents.");
  await page.getByRole("checkbox", { name: "Answerable from the documents" }).last().uncheck();
  await closeEditor(page);
  await page.getByRole("button", { name: "Save as new version" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Save as new version" });
  await dialog.getByRole("textbox").fill(`add ${question}`);
  await dialog.getByRole("button", { name: "Save as new version" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(`r${n}`, { exact: true }).first()).toBeVisible();
}

test("a dataset made in the UI from empty holds cases added one at a time, each as a new revision", async ({ page }) => {
  const name = unique(page, "manual");
  await page.goto("/evaluations");
  await page.getByRole("button", { name: "New dataset" }).first().click();
  const dialog = page.getByRole("dialog", { name: "New dataset" });
  await dialog.getByLabel("Name").fill(name);
  await dialog.getByLabel("Description").fill("Made by hand");
  await dialog.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/evaluations\/[^/?]+(\?kb=[^&]+)?$/);
  await expect(page.getByText(name).first()).toBeVisible();
  await noHorizontalOverflow(page);

  await addCaseAndSave(page, "What is the capital of Mars?", 1);
  await addCaseAndSave(page, "Who wrote the appendix?", 2);

  // r2 is the latest revision and holds both cases; a reload proves they come from the saved version, not the draft.
  const metric = (label: string) => page.locator("p", { hasText: new RegExp(`^${label}$`) }).locator("xpath=following-sibling::p[1]");
  await expect(metric("Cases")).toHaveText("2");
  await expect(metric("Unanswerable")).toHaveText("2");
  // The version list answers last here: the page must wait for it even when the version itself is already loaded.
  const detail = page.waitForResponse(/\/versions\/[^/?]+$/);
  await page.route(/\/versions\?/, async (route) => {
    await (await detail).finished();
    await route.continue();
  });
  await page.reload();
  await expect(metric("Cases")).toHaveText("2");
  await noHorizontalOverflow(page);
});
