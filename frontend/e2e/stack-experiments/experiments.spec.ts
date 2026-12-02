// Purpose: Experiment Studio against the real stack with the fake models (T17 AC1-AC3, AC9, AC13-AC14, AC18-AC20): matrix preview and launch, builder to run to live progress, cancel, retry failed, reload mid-run, results drill-down, no overflow at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made. Datasets cannot be deleted, so every run creates its own uniquely named ones.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { createDataset, experimentBody, get, post, seedStack, type Detail, type Seed } from "../stack/experiments";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";
const FAIL_ONCE = "[fake-fail-once]";
const SLOW = "[fake-slow]";
let seed: Seed;
const experimentOf = (request: APIRequestContext, id: string) => get<Detail>(request, `/experiments/${id}`);
const settled = (request: APIRequestContext, id: string, ...statuses: string[]) =>
  expect.poll(async () => statuses.includes((await experimentOf(request, id)).status), { timeout: 120_000 }).toBe(true);

const createExperiment = (request: APIRequestContext, name: string, datasetVersionId: string, extra: Record<string, unknown> = {}) =>
  post<Detail>(request, "/experiments", experimentBody(seed, name, datasetVersionId, extra), 201);

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  seed = await seedStack(request, "e2e-experiments");
  await request.dispose();
});

test("matrix preview shows two combinations, launch starts one run, a second launch creates none", async ({ page, request }) => {
  await page.goto(`/experiments?tab=matrix&kb=${seed.kbId}`);
  for (const label of ["tiny.pdf v1", `e2e-search-b-${seed.suffix} r1`, /^default r\d+$/]) await page.getByLabel(label, { exact: typeof label === "string" }).first().check();
  await page.getByLabel(new RegExp(`^${seed.searchNameA} r\\d+$`)).first().check();
  await page.getByRole("button", { name: "Preview plan" }).click();
  const combinations = page.getByRole("region", { name: "Combinations" });
  await expect(combinations.getByRole("row")).toHaveCount(3); // header + two combinations
  await expect(page.getByText("Reuse ready")).toBeVisible();
  await expect(page.getByText("Estimated cost").locator("..")).toContainText("unavailable");
  await noHorizontalOverflow(page);

  await page.getByLabel("The cost cannot be estimated; launch anyway").check();
  await page.getByRole("button", { name: "Launch" }).click();
  await expect(page).toHaveURL(/\/pipeline\?.*run=/);
  const runId = new URL(page.url()).searchParams.get("run")!;
  await waitForRun(request, runId, "completed", 150_000);

  const again = await post<{ runs: { run_id: string | null; action: string }[] }>(
    request,
    `/knowledge-bases/${seed.kbId}/ingestion-matrix`,
    { document_version_ids: [seed.documentVersionId], search_text_prompt_version_ids: [seed.searchA, seed.searchB], config_version_ids: [seed.configVersionId], dry_run: false, acknowledge_unknown_cost: true },
    202,
  );
  expect(again.runs.every((run) => run.run_id === null && run.action.startsWith("reuse_"))).toBe(true);
});

test("builder to run to live progress: variants, plan, create, run, results", async ({ page, request }) => {
  const dataset = `e2e-builder-${seed.suffix}-${page.viewportSize()!.width}`;
  const versionId = await createDataset(request, dataset, ["What is attention?", `${FAIL_ONCE} What is a head? (${dataset})`, "And its cost?"]);
  const datasetId = (await get<{ items: { id: string; name: string }[] }>(request, "/evaluation-datasets?limit=200")).items.find((d) => d.name === dataset)!.id;
  await page.goto(`/experiments/new?kb=${seed.kbId}`);
  await page.getByRole("combobox", { name: "Dataset" }).selectOption(datasetId);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("radio", { name: "One factor" }).click();
  await page.getByRole("combobox", { name: "Index variant", exact: true }).selectOption(seed.indexVariantId);
  await page.getByRole("combobox", { name: "Retrieval config", exact: true }).selectOption(seed.configVersionId);
  await page.getByRole("combobox", { name: "Answer prompt", exact: true }).selectOption(seed.answerA);
  await page.getByRole("combobox", { name: "Generation config", exact: true }).selectOption(seed.configVersionId);
  await page.getByRole("group", { name: "Values for Answer prompt" }).getByLabel(new RegExp(`e2e-answer-b-${seed.suffix} r1`)).check();
  await noHorizontalOverflow(page);
  await page.getByRole("button", { name: "Next" }).click();
  const name = `Builder ${seed.suffix}-${page.viewportSize()!.width}`;
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Next" }).click();
  const create = page.getByRole("button", { name: "Create experiment" });
  await expect(create).toBeDisabled();
  await page.getByRole("button", { name: "Preview plan" }).click();
  await expect(create).toBeEnabled();
  await expect(page.getByRole("main").getByText("Planned results", { exact: true }).locator("..")).toContainText("6");
  await noHorizontalOverflow(page);
  await create.dblclick();
  await expect(page).toHaveURL(/\/experiments\/[0-9a-f-]{36}(\?|$)/);
  const id = new URL(page.url()).pathname.split("/").pop()!;
  expect(versionId).toBeTruthy();
  const list = await get<{ items: { id: string }[] }>(request, "/experiments?limit=200");
  expect(list.items.filter((item) => item.id === id)).toHaveLength(1);

  await page.getByRole("button", { name: "Run", exact: true }).click();
  await settled(request, id, "completed_with_failures");
  const failed = (await experimentOf(request, id)).counts.failed;
  expect(failed).toBeGreaterThan(0);
  await expect(page.getByText(/\d+ of 6 succeeded/)).toBeVisible();
  await noHorizontalOverflow(page);

  await page.getByRole("button", { name: "Retry failed" }).click();
  await settled(request, id, "completed");
  expect((await experimentOf(request, id)).counts).toMatchObject({ succeeded: 6, failed: 0 });
  await expect(page.getByText("6 of 6 succeeded")).toBeVisible();
  await expect(page.getByRole("button", { name: /Retry failed|Resume unfinished/ })).toHaveCount(0);

  await page.getByRole("tab", { name: "Results" }).click();
  await expect(page.getByRole("region", { name: "Results" }).getByRole("row")).toHaveCount(7); // header + six rows
  await page.getByRole("region", { name: "Results" }).getByRole("button", { name: "v1" }).first().click();
  await expect(page.getByText("Answer", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Attempts", { exact: true })).toBeVisible();
  await noHorizontalOverflow(page);
  await page.getByRole("tab", { name: "Manifest" }).click();
  await expect(page.getByText(seed.answerB).first()).toBeVisible();
  await noHorizontalOverflow(page);
});

test("Cancel asks for confirmation, stops the run and keeps the finished rows; a reload mid-run restores the state", async ({ page, request }) => {
  const slow = await createDataset(request, `e2e-slow-${seed.suffix}-${page.viewportSize()!.width}`, Array.from({ length: 6 }, (_, i) => `${SLOW} Question ${i + 1}?`));
  const created = await createExperiment(request, `Slow ${seed.suffix}-${page.viewportSize()!.width}`, slow, { case_concurrency: 1, repetitions: 2, include_followups: false });
  const planned = created.planned;
  await page.goto(`/experiments/${created.id}`);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect.poll(async () => (await experimentOf(request, created.id)).counts.succeeded, { timeout: 60_000 }).toBeGreaterThan(0);

  await page.reload();
  await expect(page.getByRole("heading", { name: new RegExp(`^Slow ${seed.suffix}`) })).toBeVisible();
  await expect(page.getByText(/\d+ of \d+ succeeded/)).toBeVisible();
  await expect(page.getByText(`${planned} planned results`)).toBeVisible();

  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  const dialog = page.getByRole("alertdialog", { name: "Cancel this experiment?" });
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click(); // dismiss: the run goes on
  await expect(dialog).toHaveCount(0);
  expect(["queued", "running"]).toContain((await experimentOf(request, created.id)).status);

  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByRole("button", { name: "Cancel experiment" }).click();
  await settled(request, created.id, "cancelled");
  const counts = (await experimentOf(request, created.id)).counts;
  expect(counts.succeeded).toBeGreaterThan(0);
  expect(counts.cancelled).toBeGreaterThan(0);
  expect(counts.pending + counts.running).toBe(0);
  await expect(page.getByText("Cancelled", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Resume unfinished" })).toBeVisible();
  await noHorizontalOverflow(page);
});
