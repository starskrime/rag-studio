// Purpose: /pipeline lands on the run history; New run and Rerun open the one run wizard against the real stack; no mocks.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { cleanUp, nextSteps, uploadDocument, waitForRun } from "./runs";

test.describe.configure({ mode: "serial" });

let kbId = "";
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
});

const api = async <T,>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
type Run = { document_version_id: string; snapshot_id: string };
type Canonical = { canonical: { config: { version_id: string } } };

// Purpose: the landing is the past-runs list, and New run opens Run setup on the Files phase.
test("pipeline lands on past runs and New run opens the wizard", async ({ page, request }) => {
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");
  await page.goto(`/pipeline?kb=${kbId}`);
  await expect(page.getByRole("heading", { name: "Pipeline runs" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Past runs" }).getByRole("listitem")).toHaveCount(1);
  await page.getByRole("link", { name: "New run" }).click();
  await expect(page).toHaveURL(/new=1/);
  await expect(page.getByRole("heading", { name: "1. Files" })).toBeVisible();
});

// Purpose: Rerun (row and run view) opens the wizard on the past run's version and config, and Start run makes a new run with no upload.
for (const from of ["row", "run view"] as const) {
  test(`Rerun from the ${from} pre-fills the wizard and starts a new run`, async ({ page, request }) => {
    const up = await uploadDocument(request);
    kbId = up.kbId;
    await waitForRun(request, up.run_id, "completed");
    const past = await api<Run>(request, `/pipeline-runs/${up.run_id}`);
    const snapshot = await api<Canonical>(request, `/snapshots/${past.snapshot_id}`);
    const documents = (await api<{ total: number }>(request, `/knowledge-bases/${kbId}/documents`)).total;
    if (from === "row") {
      await page.goto(`/pipeline?kb=${kbId}`);
      await page.getByRole("region", { name: "Past runs" }).getByRole("link", { name: /^Rerun / }).click();
    } else {
      await page.goto(`/pipeline?run=${up.run_id}`);
      await page.getByRole("link", { name: "Rerun", exact: true }).click();
    }
    await expect(page).toHaveURL(new RegExp(`version=${past.document_version_id}.*snapshot=${past.snapshot_id}`));
    // Rerun starts from the beginning like a first run, with the past run's file already in place.
    await expect(page.getByRole("heading", { name: "1. Files" })).toBeVisible();
    await nextSteps(page, 3);
    await expect(page.getByLabel("Configuration version")).toHaveValue(snapshot.canonical.config.version_id);
    await nextSteps(page, 1);
    await page.getByRole("button", { name: "Start run" }).click();
    await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}(&kb=[^&]+)?$/);
    const runId = new URL(page.url()).searchParams.get("run")!;
    expect(runId).not.toBe(up.run_id);
    expect((await api<Run>(request, `/pipeline-runs/${runId}`)).document_version_id).toBe(past.document_version_id);
    expect((await api<{ total: number }>(request, `/knowledge-bases/${kbId}/documents`)).total).toBe(documents);
  });
}
