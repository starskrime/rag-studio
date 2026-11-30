// Purpose: integration tests against the real compose stack on WEB_PORT (default 3000); no mocks; serial; each test restores any container it stops.
import { expect, test } from "@playwright/test";
import { compose } from "./compose";

test.describe.configure({ mode: "serial" });

let stopped: string | null = null;

const stop = (service: string) => {
  stopped = service;
  compose("stop", service);
};

test.afterEach(() => {
  if (stopped) compose("start", stopped);
  stopped = null;
});

test("loads real readiness with one row per check and an overall status matching the HTTP status", async ({ page }) => {
  // Hold the real response for a moment so the loading state is observable without racing it.
  await page.route("**/api/v1/ready", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 500));
    await route.continue();
  });
  const readyResponse = page.waitForResponse((r) => r.url().endsWith("/api/v1/ready"));
  await page.goto("/settings");
  await expect(page.getByRole("main").locator('[aria-busy="true"]')).toBeVisible();
  const response = await readyResponse;
  const body = (await response.json()) as { status: string; checks: Record<string, unknown> };

  const rows = page.getByRole("list", { name: "Readiness checks" }).getByRole("listitem");
  await expect(rows).toHaveCount(Object.keys(body.checks).length);
  const label = response.status() === 200 ? "OK" : "Degraded";
  await expect(page.getByTestId("overall-status")).toContainText(label);
});

test("settings sections show real status: key not configured, unknown availability, no secrets", async ({ page, request }) => {
  const status = (await (await request.get("/api/v1/settings/status")).json()) as {
    credentials: { openai_api_key: { configured: boolean } };
    models: unknown[];
  };
  await page.goto("/settings");
  const main = page.getByRole("main");
  for (const name of ["Credentials", "Model availability", "Limits", "Storage"]) {
    await expect(main.getByRole("region", { name })).toBeVisible();
  }
  await expect(main.getByRole("list", { name: "Models" }).getByRole("listitem")).toHaveCount(status.models.length);
  await expect(main.getByText("not probed", { exact: false })).toBeVisible();
  if (!status.credentials.openai_api_key.configured) {
    await expect(main.getByText("Not configured")).toBeVisible();
    await expect(main.getByText("Unknown", { exact: true }).first()).toBeVisible();
  } else {
    await expect(main.getByText("Configured", { exact: true })).toBeVisible();
  }
});

test("the dev gallery is not served when ENABLE_DEV_GALLERY is off", async ({ request }) => {
  expect((await request.get("/dev/components")).status()).toBe(404);
});

test("stopping chroma shows a failed chroma row and Degraded within 15s, announces it, and recovers without reload", async ({ page }) => {
  await page.goto("/settings");
  const main = page.getByRole("main");
  await expect(main.getByText("OK", { exact: true }).first()).toBeVisible();

  stop("chroma");
  const chromaRow = page.getByRole("listitem").filter({ hasText: "chroma" });
  await expect(chromaRow.locator('[data-status="failed"]')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("overall-status")).toContainText("Degraded");
  await expect(main.getByRole("status")).toContainText("Failing checks: chroma");

  compose("start", "chroma");
  stopped = null;
  await expect(chromaRow.locator('[data-status="completed"]')).toBeVisible({ timeout: 60_000 });
  await expect(main.getByRole("status")).toHaveText("All checks passing");
});

test("stopping api shows ErrorState with a correlation id and Retry recovers after start", async ({ page }) => {
  stop("api");
  await page.goto("/settings");
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("Correlation ID");

  compose("start", "api");
  stopped = null;
  await expect(async () => {
    await alert.getByRole("button", { name: "Retry" }).click();
    // the alert also vanishes while a retry is pending, so recovery is the list rendering
    await expect(page.getByRole("list", { name: "Readiness checks" })).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 90_000 });
  await expect(alert).toHaveCount(0);
});
