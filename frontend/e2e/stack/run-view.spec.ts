// Purpose: the live run view against the real stack: SSE timeline, replay on reload, failure and Retry, Cancel, worker restart; no mocks.
import { expect, test, type Page } from "@playwright/test";
import { compose, setStage } from "./compose";
import { cleanUp, noHorizontalOverflow, startSecondRun, uploadDocument, waitForRun } from "./runs";

// Control files and the worker restart are stack-global, so the tests run one at a time.
test.describe.configure({ mode: "serial" });

let kbId = "";
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
});

// Purpose: the timeline moves from the stream (progress text only comes from SSE events) and ends completed.
test("upload auto-starts a run and the timeline updates from the stream", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 8, sleep_s: 0.5 });
  kbId = up.kbId;
  const stream = page.waitForRequest(/pipeline-runs\/.*\/events/);
  await page.goto(`/pipeline?run=${up.run_id}`);
  await stream;
  await expect(page.getByText(/\d+ items processed so far/)).toBeVisible();
  await expect(page.locator('[data-slot="stage-timeline"] [data-status="running"]')).toHaveCount(1);
  await expect(page.locator('[data-status="completed"]').first()).toBeVisible({ timeout: 30_000 });
  await waitForRun(request, up.run_id, "completed");
  await expect(page.locator('[data-slot="stage-timeline"] button:not([data-status="completed"])')).toHaveCount(0);
});

// Purpose: a reload replays the stored events and shows the same finished state.
test("reload shows the same state", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 2 });
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/pipeline?run=${up.run_id}`);
  const unfinished = page.locator('[data-slot="stage-timeline"] button:not([data-status="completed"])');
  await expect(page.locator('[data-slot="stage-timeline"] [data-status="completed"]').first()).toBeVisible();
  await expect(unfinished).toHaveCount(0);
  await page.reload();
  await expect(page.locator('[data-slot="stage-timeline"] [data-status="completed"]').first()).toBeVisible();
  await expect(unfinished).toHaveCount(0);
  await expect(page.getByText("Attempt 1", { exact: true })).toBeVisible();
});

// Purpose: a failing stage shows its error with a correlation ID and Retry; after the fault is cleared Retry completes the run as attempt 2.
test("a failing stage shows its error, correlation id and Retry, and Retry completes the run", async ({ page, request }) => {
  const up = await uploadDocument(request, { fail: true });
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "failed");
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(page.getByRole("alert").first()).toContainText("correlation ID");
  setStage("chunk", null);
  await page.getByRole("button", { name: "Retry" }).first().click();
  await waitForRun(request, up.run_id, "completed");
  await expect(page.locator('[data-slot="stage-timeline"] button:not([data-status="completed"])')).toHaveCount(0);
  await page.getByRole("button", { name: /Chunk/ }).click();
  await expect(page.getByText("Attempt 2", { exact: true })).toBeVisible();
});

// Purpose: Cancel needs a confirmation, then the run ends cancelled.
test("Cancel asks for confirmation then ends the run cancelled", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 60, sleep_s: 0.5 });
  kbId = up.kbId;
  await page.goto(`/pipeline?run=${up.run_id}`);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("Cancel this run?");
  await dialog.getByRole("button", { name: "Cancel run" }).click();
  await waitForRun(request, up.run_id, "cancelled");
  await expect(page.locator('[data-status="cancelled"]').first()).toBeVisible();
});

// Purpose: Documents lists Upload and Ingestion as two separate columns and the Ingestion badge links to the run.
test("Documents shows Upload and Ingestion as separate statuses", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/documents?kb=${kbId}`);
  await expect(page.getByRole("columnheader", { name: "Upload" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Ingestion" })).toBeVisible();
  const row = page.getByRole("row", { name: new RegExp(up.document.filename) });
  await expect(row.getByRole("link", { name: "Completed" })).toBeVisible();
  await row.getByRole("link", { name: "Completed" }).click();
  await expect(page).toHaveURL(new RegExp(`/pipeline\\?run=${up.run_id}(&kb=[^&]+)?$`));
});

// Purpose: killing the worker mid-stage leaves the run to the reconciler, which requeues it so it still completes (stale window 60 s, scan every 15 s).
test("restarting the worker mid-run still completes the run", async ({ page, request }) => {
  test.setTimeout(240_000);
  const up = await uploadDocument(request, { items: 40, sleep_s: 0.5 });
  kbId = up.kbId;
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(page.getByText(/\d+ items processed so far/)).toBeVisible();
  compose("restart", "worker");
  setStage("chunk", { items: 4, sleep_s: 0.2 });
  await waitForRun(request, up.run_id, "completed", 180_000);
});

// Purpose: the run view has no horizontal page overflow at the project's viewport (1440 and 390).
test("layout at 1440 and 390 has no horizontal overflow", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(page.getByRole("heading", { name: "Pipeline execution" })).toBeVisible();
  await noHorizontalOverflow(page);
});

const tile = (page: Page, stage: string) => page.locator('[data-slot="stage-timeline"] button').filter({ hasText: stage });
const announcer = (page: Page) => page.locator("p.sr-only[role=status]").filter({ hasText: /\w/ });

// Purpose: while a stage is held its tile spins, later tiles read Waiting, the header says which stage runs, and finishing it toasts, announces and updates Run history without a reload.
test("running stage spins, later stages wait, completion is announced and Run history follows", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 4, sleep_s: 1 });
  kbId = up.kbId;
  await startSecondRun(request, up.document.id);
  await page.goto(`/pipeline?run=${up.run_id}`);
  const chunk = tile(page, "Chunk");
  await expect(chunk).toHaveAttribute("data-status", "running");
  await expect(chunk.locator("svg.animate-spin")).toBeVisible();
  await expect(tile(page, "Embed")).toHaveAttribute("data-status", "pending");
  await expect(tile(page, "Embed")).toContainText("Waiting");
  await expect(page.getByText("Stage 3 of 9 · Chunk running")).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Run progress" })).toHaveAttribute("aria-valuenow", "2");
  const option = page.getByLabel("Run history").locator(`option[value="${up.run_id}"]`);
  await expect(option).toContainText("running");
  await noHorizontalOverflow(page);

  await expect(page.getByRole("status").filter({ hasText: "Chunk completed" }).first()).toBeVisible({ timeout: 30_000 });
  await expect(announcer(page).first()).toContainText("Chunk completed");
  await expect(option).toContainText("completed", { timeout: 30_000 });
});

// Purpose: a stage held under reduced motion keeps a static mark (no running animation).
test("reduced motion stops the running spinner", async ({ page, request }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const up = await uploadDocument(request, { items: 4, sleep_s: 1 });
  kbId = up.kbId;
  await page.goto(`/pipeline?run=${up.run_id}`);
  const icon = tile(page, "Chunk").locator("svg").first();
  await expect(tile(page, "Chunk")).toHaveAttribute("data-status", "running");
  await expect(icon).toHaveCSS("animation-name", "none");
});

// Purpose: a stage that fails while the run is watched leaves a toast that stays until dismissed, the tile reads failed, Dismiss removes it, and Retry (not covered by the toast) completes the run.
test("a failing stage leaves a sticky toast and Retry still works", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 3, sleep_s: 1 });
  kbId = up.kbId;
  setStage("embed", { fail: true });
  await page.goto(`/pipeline?run=${up.run_id}`);
  await expect(tile(page, "Chunk")).toHaveAttribute("data-status", "running");
  const toast = page.getByText("Embed failed", { exact: true });
  await expect(toast).toBeVisible({ timeout: 30_000 });
  await expect(tile(page, "Embed")).toHaveAttribute("data-status", "failed");
  await page.waitForTimeout(6000); // longer than the 5 s auto-dismiss: a failed toast must stay
  await expect(toast).toBeVisible();
  await page.getByRole("button", { name: "Dismiss notification" }).click();
  await expect(toast).toHaveCount(0);
  setStage("embed", null);
  await page.getByRole("button", { name: "Retry" }).first().click();
  await waitForRun(request, up.run_id, "completed");
});

// Purpose: the run history lists the knowledge base's past runs newest first, and a row opens that run's stored timeline.
test("Past runs on the run history open a finished run", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 2 });
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  const second = await startSecondRun(request, up.document.id);
  await waitForRun(request, second, "completed");
  await page.goto(`/pipeline?kb=${kbId}`);
  const rows = page.getByRole("region", { name: "Past runs" }).getByRole("listitem");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText(up.document.filename);
  await rows.last().getByRole("link").first().click();
  await expect(page).toHaveURL(new RegExp(`run=${up.run_id}`));
  await expect(page.locator('[data-slot="stage-timeline"] [data-status="completed"]').first()).toBeVisible();
  await expect(page.locator('[data-slot="stage-timeline"] button:not([data-status="completed"])')).toHaveCount(0);
});
