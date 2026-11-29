// Protects AC 10 (state components) and AC 12 (gallery is reachable when the flag is on). Fixtures are component data, not product data.
// The flag-off 404 case is covered by Task 8's production run without ENABLE_DEV_GALLERY.
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/dev/components");
});

test("renders all 7 statuses with distinct icon and text", async ({ page }) => {
  const badges = page.locator('[data-slot="badge"][data-status]');
  await expect(badges).toHaveCount(7);

  const icons = new Set<string>();
  const texts = new Set<string>();
  for (const badge of await badges.all()) {
    icons.add((await badge.locator("svg").getAttribute("class")) ?? "");
    texts.add((await badge.innerText()).trim());
  }
  expect(icons.size).toBe(7);
  expect(texts.size).toBe(7);

  const skipped = page.locator('[data-status="skipped"]');
  await expect(skipped).not.toHaveClass(/error|destructive/);
});

test("ErrorState shows message, correlation id and Retry only", async ({ page }) => {
  const error = page.getByRole("alert").filter({ hasText: "Could not load documents" });
  await expect(error).toBeVisible();
  await expect(error).toContainText("req_8f3a2c91");
  await expect(error.getByRole("button")).toHaveText(["Retry"]);
  await expect(error).not.toContainText(/\bat .*\(|Traceback|stack/i);
});
