// Purpose: UI-state tests using page.route; they prove rendering and retry, not backend behavior.
import { expect, test, type Page } from "@playwright/test";

type Checks = Record<string, { ok: boolean; detail?: string | null }>;

async function mockReady(page: Page, status: number, body: { status: string; checks: Checks }) {
  await page.route("**/api/v1/ready", (route) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }),
  );
}

const desktopOnly = () => test.skip(test.info().project.name !== "desktop");

test("degraded 503 shows failed row with detail and Degraded badge", async ({ page }) => {
  desktopOnly();
  desktopOnly();
  await mockReady(page, 503, {
    status: "degraded",
    checks: { redis: { ok: true }, worker: { ok: false, detail: "no worker replied to ping" } },
  });
  await page.goto("/settings");
  const main = page.getByRole("main");
  await expect(main.getByRole("list", { name: "Readiness checks" }).locator('[data-status="failed"]')).toHaveCount(1);
  await expect(page.getByTestId("overall-status")).toContainText("Degraded");
  await expect(main.getByText("no worker replied to ping")).toBeVisible();
  await expect(main.getByText("1/2")).toBeVisible();
});

test("unreachable API shows ErrorState with correlation id and Retry recovers", async ({ page }) => {
  desktopOnly();
  await page.route("**/api/v1/ready", (route) => route.abort());
  await page.goto("/settings");
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("Correlation ID");
  await page.unrouteAll();
  await mockReady(page, 200, { status: "ok", checks: { redis: { ok: true } } });
  await alert.getByRole("button", { name: "Retry" }).click();
  await expect(alert).toHaveCount(0);
  await expect(page.getByRole("main").getByText("OK", { exact: true }).first()).toBeVisible();
});

test("1000-char unbroken detail never widens the page, truncating with a tooltip on wide screens and wrapping on narrow ones", async ({
  page,
}, info) => {
  const detail = "x".repeat(1000);
  await mockReady(page, 503, { status: "degraded", checks: { chroma: { ok: false, detail } } });
  await page.goto("/settings");
  const text = page.getByRole("main").getByText(detail);
  await expect(text).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  if (info.project.name === "mobile") {
    // No hover on touch: the whole detail is laid out in the page.
    expect(await text.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  } else {
    expect(await text.evaluate((el) => el.scrollWidth > el.clientWidth)).toBe(true);
    await text.hover();
    await expect(page.getByRole("tooltip")).toContainText(detail);
  }
});

test("empty checks renders 0/0 and no rows", async ({ page }) => {
  desktopOnly();
  await mockReady(page, 200, { status: "ok", checks: {} });
  await page.goto("/settings");
  await expect(page.getByRole("main").getByText("0/0")).toBeVisible();
  await expect(page.getByRole("list", { name: "Readiness checks" }).getByRole("listitem")).toHaveCount(0);
});

test("unknown extra check key renders a row", async ({ page }) => {
  desktopOnly();
  await mockReady(page, 200, { status: "ok", checks: { quantum_flux: { ok: true } } });
  await page.goto("/settings");
  await expect(page.getByRole("list", { name: "Readiness checks" }).getByRole("listitem")).toHaveCount(1);
  await expect(page.getByRole("main").getByText("quantum_flux")).toBeVisible();
});
