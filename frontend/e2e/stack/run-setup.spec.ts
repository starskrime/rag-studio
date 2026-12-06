// Purpose: the run setup wizard and the Reprocess hand-off against the real stack with the worker's test stages; no mocks.
import { expect, test } from "@playwright/test";
import { PIPELINE_ORDER } from "../../src/lib/stages";
import { setStage } from "./compose";
import { cleanUp, nextSteps, noHorizontalOverflow, uploadDocument, waitForRun } from "./runs";

// Control files are global to the stack, so the tests run one at a time.
test.describe.configure({ mode: "serial" });

let kbId = "";
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
});

const runsOf = async (request: import("@playwright/test").APIRequestContext, docId: string) =>
  ((await (await request.get(`/api/v1/documents/${docId}/runs`)).json()) as { total: number }).total;

// Purpose: the preview shows the resolved snapshot (hash, variant) and Start run opens the new run's page.
test("wizard preview shows the resolved snapshot and starting navigates to the run", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  await nextSteps(page, 4);
  await expect(page.getByRole("heading", { name: "Resolved snapshot" })).toBeVisible();
  await expect(page.getByText(/Index variant/)).toBeVisible();
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}(&kb=[^&]+)?$/);
  await expect(page.getByRole("heading", { name: "Document ingestion" })).toBeVisible();
  expect(await runsOf(request, up.document.id)).toBe(2);
});

// Purpose: the stepper lists the five steps in order, aria-current follows Next and Back, done tiles go back, Start run only exists on the last step, and the real run's stages follow PIPELINE_ORDER.
test("stepper order, current step and Start run only on the last step", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  const stages = (await (await request.get(`/api/v1/pipeline-runs/${up.run_id}/stages`)).json()) as { stage: string }[];
  expect([...new Set(stages.map((row) => row.stage))]).toEqual([...PIPELINE_ORDER]);

  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  const steps = page.getByRole("list", { name: "Pipeline phases" }).getByRole("listitem");
  await expect(steps).toHaveText([/Files/, /Partitioning/, /Chunking/, /Profile and prompts/, /Review and run/]);
  for (let index = 0; index < 5; index++) {
    await expect(steps.nth(index).locator('[aria-current="step"]')).toHaveCount(1);
    await expect(page.getByRole("button", { name: "Start run" })).toHaveCount(index === 4 ? 1 : 0);
    if (index < 4) await nextSteps(page, 1);
  }
  await expect(page.getByRole("list", { name: "Stages that will run" }).getByRole("listitem")).toHaveCount(8);
  await page.getByRole("button", { name: "Back" }).click();
  await expect(steps.nth(3).locator('[aria-current="step"]')).toHaveCount(1);
  await steps.nth(1).getByRole("button").click();
  await expect(page.getByRole("heading", { name: "2. Partitioning" })).toBeFocused();
  await expect(steps.nth(1).locator('[aria-current="step"]')).toHaveCount(1);
});

// Purpose: a double click sends one launch (disabled button, same Idempotency-Key), so exactly one run is added.
test("double click on Start run creates one run", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  setStage("chunk", { items: 4, sleep_s: 0.5 });
  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  await nextSteps(page, 4);
  await expect(page.getByRole("button", { name: "Start run" })).toBeEnabled();
  await page.getByRole("button", { name: "Start run" }).dblclick();
  await expect(page).toHaveURL(/\/pipeline\?run=/);
  expect(await runsOf(request, up.document.id)).toBe(2);
});

// Purpose: starting while the same version and configuration already run shows 409 run_in_progress with a link to that run.
test("409 run_in_progress links to the existing run", async ({ page, request }) => {
  const up = await uploadDocument(request, { items: 30, sleep_s: 0.5 });
  kbId = up.kbId;
  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  await nextSteps(page, 4);
  await expect(page.getByRole("button", { name: "Start run" })).toBeEnabled();
  await page.getByRole("button", { name: "Start run" }).click();
  await page.getByRole("link", { name: "Open the running run" }).click();
  await expect(page).toHaveURL(new RegExp(`/pipeline\\?run=${up.run_id}(&kb=[^&]+)?$`));
});

// Purpose: Reprocess creates the next version and opens the wizard with that document and version preselected.
test("Reprocess opens the wizard on the new version", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/documents?kb=${kbId}&doc=${up.document.id}`);
  await page.getByRole("button", { name: "Reprocess" }).click();
  await expect(page).toHaveURL(/\/pipeline\?.*document=.*version=/);
  await expect(page.getByText(/Reprocessing .*version 2/)).toBeVisible();
  await expect(page.getByLabel("Document version")).toHaveCount(0);
});

// Purpose: the wizard has no horizontal page overflow at the project's viewport (1440 and 390).
test("layout at 1440 and 390 has no horizontal overflow", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  await expect(page.getByRole("heading", { name: "Run setup" })).toBeVisible();
  for (let phase = 0; phase < 5; phase++) {
    await noHorizontalOverflow(page);
    if (phase < 4) await page.getByRole("button", { name: "Next" }).click();
  }
});
