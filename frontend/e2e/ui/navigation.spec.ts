// Protects AC 1, 2, 3 and the nav contract: item order, redirect, disabled items, shell sizing, not-found.
import { expect, test } from "@playwright/test";

const items = [
  ["Overview", "T12"],
  ["Knowledge Bases", "T03"],
  ["Documents", "T04"],
  ["Pipeline Explorer", "T07"],
  ["Prompt Studio", "T05"],
  ["Configuration", "T06"],
  ["Vector Explorer", "T13"],
  ["Chat Playground", "T15"],
  ["Evaluations", "T16"],
  ["Experiments", "T17"],
  ["Settings", undefined],
] as const;

test("lists 11 items in spec order", async ({ page }) => {
  await page.goto("/settings");
  const entries = page.getByRole("navigation", { name: "Primary" }).locator("a, button");
  await expect(entries).toHaveCount(11);
  for (const [i, [label]] of items.entries()) {
    await expect(entries.nth(i)).toContainText(label);
  }
});

test("root redirects to /settings and marks it aria-current", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/settings$/);
  await expect(
    page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Settings" }),
  ).toHaveAttribute("aria-current", "page");
});

test("disabled items show ticket ids and do not navigate", async ({ page }) => {
  await page.goto("/settings");
  const nav = page.getByRole("navigation", { name: "Primary" });
  for (const [label, ticket] of items) {
    if (!ticket) continue;
    const item = nav.locator("button", { hasText: label });
    await expect(item).toContainText(ticket);
    await expect(item).toHaveAttribute("aria-disabled", "true");
    expect(await item.evaluate((el) => el.tagName)).toBe("BUTTON");
    await item.click({ force: true }); // Playwright treats aria-disabled as not actionable
    await expect(page).toHaveURL(/\/settings$/);
    await item.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/settings$/);
  }
});

test("desktop sidebar is 232px and breadcrumb-free shell has no horizontal overflow", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  await page.goto("/settings");
  const box = await page.locator("aside").boundingBox();
  expect(box?.width).toBe(232);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
  );
  expect(overflow).toBe(true);
});

test("collapse toggle shrinks the sidebar to 56px", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect.poll(async () => (await page.locator("aside").boundingBox())?.width).toBe(56);
});

test("unknown route renders the styled not-found with a link to Settings", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("main").getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
});
