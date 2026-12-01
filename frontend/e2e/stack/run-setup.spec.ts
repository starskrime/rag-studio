// Purpose: the run setup wizard and the Reprocess hand-off against the real stack with the worker's test stages; no mocks.
import { expect, test } from "@playwright/test";
import { setStage } from "./compose";
import { cleanUp, noHorizontalOverflow, uploadDocument, waitForRun } from "./runs";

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
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Resolved snapshot" })).toBeVisible();
  await expect(page.getByText(/Index variant/)).toBeVisible();
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Document ingestion" })).toBeVisible();
  expect(await runsOf(request, up.document.id)).toBe(2);
});

// Purpose: a double click sends one launch (disabled button, same Idempotency-Key), so exactly one run is added.
test("double click on Start run creates one run", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  setStage("chunk", { items: 4, sleep_s: 0.5 });
  await page.goto(`/pipeline?kb=${kbId}&document=${up.document.id}`);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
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
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("button", { name: "Start run" })).toBeEnabled();
  await page.getByRole("button", { name: "Start run" }).click();
  await page.getByRole("link", { name: "Open the running run" }).click();
  await expect(page).toHaveURL(new RegExp(`/pipeline\\?run=${up.run_id}$`));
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
  for (let phase = 0; phase < 3; phase++) {
    await noHorizontalOverflow(page);
    if (phase < 2) await page.getByRole("button", { name: "Next" }).click();
  }
});
