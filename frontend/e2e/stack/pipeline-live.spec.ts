// Purpose: the pipeline explorer follows a live run, shows Reconnecting while offline and recovers to the API state; failed runs retry once; Cancel exists only while running.
// Needs the worker's test stages: `APP_ENV=test RAG_TEST_STAGES=true API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`. No OpenAI call is made.
import { expect, test } from "@playwright/test";
import { setStage } from "./compose";
import { cleanUp, uploadDocument, waitForRun } from "./runs";

// Control files are stack-global, so the tests run one at a time.
test.describe.configure({ mode: "serial" });

let kbId = "";
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
});

const timeline = '[data-slot="stage-timeline"] button';

test("timeline updates live, offline shows Reconnecting, online recovers to API state", async ({ page, request, context }) => {
  const up = await uploadDocument(request, { items: 24, sleep_s: 0.5 });
  kbId = up.kbId;
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(page.getByText(/\d+ items processed so far/)).toBeVisible();
  await expect(page.getByText("Reconnecting to live updates...")).toHaveCount(0);

  await context.setOffline(true);
  await expect(page.getByText("Reconnecting to live updates...")).toBeVisible({ timeout: 20_000 });
  await context.setOffline(false);
  await expect(page.getByText("Reconnecting to live updates...")).toHaveCount(0, { timeout: 30_000 });

  await waitForRun(request, up.run_id, "completed", 60_000);
  const stages = (await (await request.get(`/api/v1/pipeline-runs/${up.run_id}/stages`)).json()) as { status: string }[];
  await expect(page.locator(timeline)).toHaveCount(stages.length);
  for (const [index, stage] of stages.entries()) await expect(page.locator(timeline).nth(index)).toHaveAttribute("data-status", stage.status);
});

test("failed run shows error and Retry reaches completed", async ({ page, request }) => {
  const up = await uploadDocument(request, { fail: true });
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "failed");
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(page.getByRole("alert").filter({ hasText: "correlation ID" }).first()).toBeVisible();

  setStage("chunk", null);
  let retries = 0;
  await page.route(/\/pipeline-runs\/[^/]+\/retry$/, async (route) => {
    retries += 1;
    await new Promise((resolve) => setTimeout(resolve, 1000));
    await route.continue();
  });
  const retry = page.getByRole("button", { name: "Retry" }).first();
  await retry.click();
  await expect(retry).toBeDisabled();
  await waitForRun(request, up.run_id, "completed", 60_000);
  expect(retries).toBe(1);
  await expect(page.getByRole("button", { name: "Retry" })).toHaveCount(0);
});

test("cancel only while running behind confirmation", async ({ page, request }) => {
  const done = await uploadDocument(request, null);
  kbId = done.kbId;
  await waitForRun(request, done.run_id, "completed");
  await page.goto(`/pipeline?run=${done.run_id}`);
  await expect(page.getByRole("heading", { name: "Pipeline execution" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Cancel", exact: true })).toHaveCount(0);
  await cleanUp(request, kbId);

  const up = await uploadDocument(request, { items: 60, sleep_s: 0.5 });
  kbId = up.kbId;
  await page.goto(`/pipeline?run=${up.run_id}`);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(await (await request.get(`/api/v1/pipeline-runs/${up.run_id}`)).json()).toMatchObject({ status: "running" });
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await dialog.getByRole("button", { name: "Cancel run" }).click();
  await waitForRun(request, up.run_id, "cancelled");
  await expect(page.getByRole("button", { name: "Cancel", exact: true })).toHaveCount(0);
});
