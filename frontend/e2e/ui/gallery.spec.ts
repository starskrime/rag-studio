// Protects AC 10 (state components) and AC 12 (gallery is reachable when the flag is on). Fixtures are component data, not product data.
// The flag-off 404 case is covered by e2e/stack/settings.spec.ts against the stack, which runs without ENABLE_DEV_GALLERY.
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/dev/components");
});

test("renders all 7 statuses with distinct icon and text", async ({ page }) => {
  onlyOn("desktop");
  const badges = page.getByTestId("status-badges").locator('[data-slot="badge"][data-status]');
  await expect(badges).toHaveCount(7);

  const icons = new Set<string>();
  const texts = new Set<string>();
  for (const badge of await badges.all()) {
    icons.add((await badge.locator("svg").getAttribute("class")) ?? "");
    texts.add((await badge.innerText()).trim());
  }
  expect(icons.size).toBe(7);
  expect(texts.size).toBe(7);

  const skipped = page.getByTestId("status-badges").locator('[data-status="skipped"]');
  await expect(skipped).not.toHaveClass(/error|destructive/);
});

test("ErrorState shows message, correlation id and Retry only", async ({ page }) => {
  onlyOn("desktop");
  const error = page.getByRole("alert").filter({ hasText: "Could not load documents" });
  await expect(error).toBeVisible();
  await expect(error).toContainText("req_8f3a2c91");
  await expect(error.getByRole("button")).toHaveText(["Retry"]);
  await expect(error).not.toContainText(/\bat .*\(|Traceback|stack/i);
});

// Protects AC 10 (layout and interaction components). All fixtures are labelled not live.
function onlyOn(project: string) {
  test.skip(test.info().project.name !== project, `${project} layout only`);
}

test("SplitPane shows a separator at 1440", async ({ page }) => {
  onlyOn("desktop");
  const pane = page.getByTestId("split-pane");
  await expect(pane.getByRole("separator")).toBeVisible();
  await expect(pane.getByRole("tab")).toHaveCount(0);
  await expect(pane.getByText("Left pane content")).toBeVisible();
  await expect(pane.getByText("Right pane content")).toBeVisible();
});

test("SplitPane shows tabs at 1024", async ({ page }) => {
  onlyOn("tablet");
  const pane = page.getByTestId("split-pane");
  await expect(pane.getByRole("tab")).toHaveText(["Source", "Preview"]);
  await expect(pane.getByRole("separator")).toHaveCount(0);
  await expect(pane.getByText("Left pane content")).toBeVisible();
  await expect(pane.getByText("Right pane content")).toHaveCount(0);
  await pane.getByRole("tab", { name: "Preview" }).click();
  await expect(pane.getByText("Right pane content")).toBeVisible();
});

test("SplitPane stacks at 390", async ({ page }) => {
  onlyOn("mobile");
  const pane = page.getByTestId("split-pane");
  await expect(pane.getByRole("separator")).toHaveCount(0);
  await expect(pane.getByRole("tab")).toHaveCount(0);
  const left = await pane.getByText("Left pane content").boundingBox();
  const right = await pane.getByText("Right pane content").boundingBox();
  expect(right!.y).toBeGreaterThan(left!.y + left!.height - 1);
});

for (const width of [1280, 900, 390]) {
  test(`StageTimeline tiles share one width at ${width} without widening the page`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const tiles = page.locator('[data-slot="stage-timeline"]').first().locator("button");
    const widths = await tiles.evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().width)));
    expect(new Set(widths).size).toBe(1);
    const doc = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(doc).toBeLessThanOrEqual(0);
  });
}

test("StageTimeline draws a decorative arrow between tiles at desktop width", async ({ page }) => {
  onlyOn("desktop");
  const timeline = page.locator('[data-slot="stage-timeline"]').first();
  const tiles = await timeline.locator("button").count();
  await expect(timeline.locator('svg[aria-hidden="true"].lucide-chevron-right')).toHaveCount(tiles - 1);
  const doc = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(doc).toBeLessThanOrEqual(0);
});

test("StageTimeline tints each tile by status and marks the selected one apart from the running one", async ({ page }) => {
  onlyOn("desktop");
  const timeline = page.locator('[data-slot="stage-timeline"]');
  const border = (status: string) =>
    timeline.locator(`[data-status="${status}"]`).first().evaluate((el) => getComputedStyle(el).borderColor);
  expect(new Set([await border("completed"), await border("running"), await border("pending")]).size).toBe(3);
  await timeline.getByRole("button", { name: /Embed/ }).click();
  const running = timeline.locator('[data-status="running"]').first();
  await expect(running).not.toHaveAttribute("aria-current", "step");
  expect(await timeline.locator('[aria-current="step"]').evaluate((el) => getComputedStyle(el).boxShadow)).not.toBe("none");
});

test("StageTimeline select fires onSelect once per click", async ({ page }) => {
  onlyOn("desktop");
  const timeline = page.locator('[data-slot="stage-timeline"]');
  await timeline.getByRole("button", { name: /Chunk/ }).click();
  await expect(page.getByTestId("timeline-selected")).toHaveText("chunk:1");
  await expect(timeline.locator('[aria-current="step"]')).toHaveText(/Chunk/);
  await timeline.getByRole("button", { name: /Embed/ }).click();
  await expect(page.getByTestId("timeline-selected")).toHaveText("embed:2");
});

test("ConfirmDialog runs onConfirm once on a double click and restores focus to the trigger", async ({ page }) => {
  onlyOn("desktop");
  const trigger = page.getByRole("button", { name: "Delete fixture" });
  await trigger.click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Confirm delete" }).dblclick();
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  await expect(page.getByTestId("confirm-count")).toHaveText("1");
  await expect(trigger).toBeFocused();
});

test("ConfirmDialog stays open and shows the error when onConfirm rejects", async ({ page }) => {
  onlyOn("desktop");
  await page.getByRole("button", { name: "Delete failing fixture" }).click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByRole("button", { name: "Confirm delete" }).click();
  await expect(dialog).toContainText("Fixture delete failed");
  await expect(dialog.getByRole("button", { name: "Confirm delete" })).toBeEnabled();
});

test("JsonViewer renders markup-like strings as text", async ({ page }) => {
  onlyOn("desktop");
  const viewer = page.getByTestId("json-viewer");
  await expect(viewer).toContainText("<img src=x onerror=alert(1)>");
  await expect(viewer.locator("img")).toHaveCount(0);
});

test("JsonViewer collapses and expands a node", async ({ page }) => {
  onlyOn("desktop");
  const viewer = page.getByTestId("json-viewer");
  await expect(viewer).toContainText("deep-value");
  await viewer.getByRole("button", { name: /nested/ }).click();
  await expect(viewer).not.toContainText("deep-value");
  await viewer.getByRole("button", { name: /nested/ }).click();
  await expect(viewer).toContainText("deep-value");
});
