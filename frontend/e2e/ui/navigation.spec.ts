// Protects AC 1-5, 14, 15 and the nav contract: item order, redirect, disabled items, shell sizing, rail and drawer, motion, focus, not-found.
import { expect, test, type Page } from "@playwright/test";

const items = [
  ["Overview", "T12"],
  ["Knowledge Bases", undefined],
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

const primary = (page: Page) => page.getByRole("navigation", { name: "Primary" });
const menuButton = (page: Page) => page.getByRole("button", { name: "Open navigation" });

// Below 1280 labels live in the Sheet, so open it; at 1280+ the sidebar is already labelled.
async function labelledNav(page: Page) {
  if (await menuButton(page).isVisible()) await menuButton(page).click();
  return primary(page);
}

test("lists 11 items in spec order", async ({ page }) => {
  await page.goto("/settings");
  const entries = (await labelledNav(page)).locator("a, button[aria-disabled]");
  await expect(entries).toHaveCount(11);
  for (const [i, [label]] of items.entries()) {
    await expect(entries.nth(i)).toContainText(label);
  }
});

test("root redirects to the first enabled item, /knowledge-bases, and marks it aria-current", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/knowledge-bases$/);
  await expect((await labelledNav(page)).getByRole("link", { name: "Knowledge Bases" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});

test("disabled items show ticket ids and do not navigate", async ({ page }) => {
  await page.goto("/settings");
  const nav = await labelledNav(page);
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

test("desktop sidebar is 232px, the breadcrumb reads Settings and nothing overflows", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  await page.goto("/settings");
  const box = await page.locator("aside").boundingBox();
  expect(box?.width).toBe(232);
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toHaveText("Settings");
});

test("collapse toggle shrinks the sidebar to 56px", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect.poll(async () => (await page.locator("aside").boundingBox())?.width).toBe(56);
});

test("unknown route renders the styled not-found with a link to the first enabled item", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("main").getByRole("link", { name: "Knowledge Bases" })).toHaveAttribute(
    "href",
    "/knowledge-bases",
  );
});

test("tablet rail icons have accessible names and tooltips", async ({ page }, info) => {
  test.skip(info.project.name !== "tablet");
  await page.goto("/settings");
  expect((await page.locator("aside").boundingBox())?.width).toBe(56);
  for (const [label, ticket] of items) {
    await expect(
      primary(page).getByRole(ticket ? "button" : "link", {
        name: label,
      }),
    ).toBeVisible();
  }
  await primary(page).getByRole("link", { name: "Settings" }).hover();
  await expect(page.getByRole("tooltip")).toContainText("Settings");
  await primary(page).getByRole("button", { name: "Overview" }).focus();
  await expect(page.getByRole("tooltip").filter({ hasText: "Overview: delivered in T12" })).toBeVisible();
});

test("tablet expand control opens an overlay with labels, Escape closes it and focus returns to the control", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "tablet");
  await page.goto("/settings");
  await menuButton(page).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Knowledge Bases")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
});

test("mobile drawer lists 11 items, traps focus, closes on Escape and outside tap, restores focus to the menu button", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "mobile");
  await page.goto("/settings");
  await expect(page.locator("aside")).toBeHidden();
  await menuButton(page).tap();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("a, button[aria-disabled]")).toHaveCount(11);
  for (let i = 0; i < 16; i++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
  await menuButton(page).tap();
  await expect(dialog).toBeVisible();
  await page.locator("[data-slot=sheet-overlay]").tap({ position: { x: 380, y: 400 } }); // waits for the slide-in to settle
  await expect(dialog).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
});

test("no horizontal overflow at each size", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(
    true,
  );
});

test("resizing past 1280 closes the sheet and keeps route and search params", async ({ page }, info) => {
  test.skip(info.project.name !== "tablet");
  await page.goto("/settings?kb=1");
  await menuButton(page).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page).toHaveURL(/\/settings\?kb=1$/);
});

test("shell works when localStorage throws", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  await page.addInitScript(() => {
    const fail = () => {
      throw new Error("blocked");
    };
    Storage.prototype.getItem = fail;
    Storage.prototype.setItem = fail;
  });
  await page.goto("/settings");
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect.poll(async () => (await page.locator("aside").boundingBox())?.width).toBe(56);
});

test("reduced motion removes a transition the page has without it", async ({ page }) => {
  await page.goto("/settings");
  const refresh = page.getByRole("button", { name: "Refresh" });
  const duration = () => refresh.evaluate((el) => parseFloat(getComputedStyle(el).transitionDuration));
  expect(await duration()).toBeGreaterThan(0.01);
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await duration()).toBeLessThanOrEqual(0.00001);
});

test("tab order is skip link, sidebar items, top bar, main", async ({ page }, info) => {
  test.skip(info.project.name === "mobile");
  await page.goto("/settings");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Tab");
  expect(await page.evaluate(() => document.activeElement?.closest("aside") !== null)).toBe(true);
  for (let i = 0; i < 11; i++) await page.keyboard.press("Tab");
  expect(await page.evaluate(() => document.activeElement?.closest("header") !== null)).toBe(true);
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
});

test("focused elements show a 2px brand outline", async ({ page }, info) => {
  await page.goto("/settings");
  const toggle =
    info.project.name === "desktop" ? page.getByRole("button", { name: "Collapse sidebar" }) : menuButton(page);
  for (const el of [primary(page).first().locator("a, button").first(), toggle]) {
    if (!(await el.isVisible())) continue;
    await el.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    // outline-color eases in with the element's color transition, so poll for the settled value.
    await expect
      .poll(() =>
        el.evaluate((n) => {
          const s = getComputedStyle(n);
          return [s.outlineWidth, s.outlineStyle, s.outlineColor];
        }),
      )
      .toEqual(["2px", "solid", "rgb(56, 189, 248)"]);
  }
});

test("touch targets are at least 40px at 390", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile");
  await page.goto("/settings");
  const toggle = await menuButton(page).boundingBox();
  expect(toggle?.width).toBeGreaterThanOrEqual(40);
  expect(toggle?.height).toBeGreaterThanOrEqual(40);
  await menuButton(page).tap();
  for (const box of await page
    .getByRole("dialog")
    .locator("a, button[aria-disabled]")
    .evaluateAll((els) => els.map((e) => e.getBoundingClientRect().height))) {
    expect(box).toBeGreaterThanOrEqual(40);
  }
});

// Evidence for review: written to the git-ignored test-results/ folder, one PNG per viewport.
test("screenshot per viewport", async ({ page }, info) => {
  await page.goto("/settings");
  await page.screenshot({ path: info.outputPath(`shell-${info.project.name}.png`) });
});

test("responses carry nosniff, same-origin referrer and frame-ancestors none", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop");
  const response = await page.goto("/settings");
  const headers = response?.headers() ?? {};
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["referrer-policy"]).toBe("same-origin");
  expect(headers["content-security-policy"]).toBe("frame-ancestors 'none'");
});
