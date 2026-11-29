// Purpose: integration tests against the real compose stack on :3000; no mocks; serial; each test restores any container it stops.
import { expect, test } from "@playwright/test";
import { composeStart, composeStop } from "./compose";

test.describe.configure({ mode: "serial" });

let stopped: string | null = null;

const stop = (service: string) => {
  stopped = service;
  composeStop(service);
};

test.afterEach(() => {
  if (stopped) composeStart(stopped);
  stopped = null;
});

test("loads real readiness with one row per check and an overall status matching the HTTP status", async ({ page }) => {
  const readyResponse = page.waitForResponse((r) => r.url().endsWith("/api/v1/ready"));
  await page.goto("/settings");
  await expect(page.getByRole("main").locator('[aria-busy="true"]')).toBeVisible();
  const response = await readyResponse;
  const body = (await response.json()) as { status: string; checks: Record<string, unknown> };

  const rows = page.getByRole("list", { name: "Readiness checks" }).getByRole("listitem");
  await expect(rows).toHaveCount(Object.keys(body.checks).length);
  const label = response.status() === 200 ? "OK" : "Degraded";
  await expect(page.getByRole("main").getByText(label, { exact: true }).first()).toBeVisible();
});

test("stopping chroma shows a failed chroma row and Degraded within 15s, announces it, and recovers without reload", async ({ page }) => {
  await page.goto("/settings");
  const main = page.getByRole("main");
  await expect(main.getByText("OK", { exact: true }).first()).toBeVisible();

  stop("chroma");
  const chromaRow = page.getByRole("listitem").filter({ hasText: "chroma" });
  await expect(chromaRow.locator('[data-status="failed"]')).toBeVisible({ timeout: 15_000 });
  await expect(main.getByText("Degraded")).toBeVisible();
  await expect(main.getByRole("status")).toContainText("Failing checks: chroma");

  composeStart("chroma");
  stopped = null;
  await expect(chromaRow.locator('[data-status="completed"]')).toBeVisible({ timeout: 60_000 });
  await expect(main.getByRole("status")).toHaveText("All checks passing");
});

test("stopping api shows ErrorState with a correlation id and Retry recovers after start", async ({ page }) => {
  stop("api");
  await page.goto("/settings");
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("Correlation ID");

  composeStart("api");
  stopped = null;
  await expect(async () => {
    await alert.getByRole("button", { name: "Retry" }).click();
    await expect(alert).toHaveCount(0, { timeout: 2_000 });
  }).toPass({ timeout: 90_000 });
  await expect(page.getByRole("list", { name: "Readiness checks" })).toBeVisible();
});
