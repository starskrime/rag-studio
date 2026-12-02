// Purpose: Experiment Studio against the real stack with the fake models (T17 AC1-AC3, AC9, AC13-AC14, AC18-AC20): matrix preview and launch, builder to run to live progress, cancel, retry failed, reload mid-run, results drill-down, no overflow at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made. Datasets cannot be deleted, so every run creates its own uniquely named ones.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type APIRequestContext } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const pdf = readFileSync(resolve(__dirname, "../../../backend/tests/fixtures/tiny.pdf"));
const SHA = createHash("sha256").update(pdf).digest("hex");
const FAIL_ONCE = "[fake-fail-once]";
const SLOW = "[fake-slow]";
const seed = { kbId: "", documentVersionId: "", indexVariantId: "", configVersionId: "", answerA: "", answerB: "", rewrite: "", judge: "", searchA: "", searchB: "", searchNameA: "", suffix: "" };
type Detail = { id: string; status: string; planned: number; counts: Record<string, number>; variants: { id: string; label: string }[] };
type Prompt = { id: string; name: string; purpose: string; latest_version: { id: string }; default_version_id: string | null };

const get = async <T>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
const post = async <T>(request: APIRequestContext, path: string, data: unknown, status: number) => {
  const response = await request.post(`/api/v1${path}`, { data });
  expect(response.status(), await response.text()).toBe(status);
  return (await response.json()) as T;
};
const experimentOf = (request: APIRequestContext, id: string) => get<Detail>(request, `/experiments/${id}`);
const settled = (request: APIRequestContext, id: string, ...statuses: string[]) =>
  expect.poll(async () => statuses.includes((await experimentOf(request, id)).status), { timeout: 120_000 }).toBe(true);

const defaultPrompt = async (request: APIRequestContext, purpose: string) =>
  (await get<{ items: Prompt[] }>(request, `/prompts?purpose=${purpose}&limit=200`)).items.find((prompt) => prompt.default_version_id)!;
const clonePrompt = (request: APIRequestContext, source: Prompt, name: string) => post<Prompt>(request, `/prompts/${source.id}/clone`, { name }, 201);

async function createDataset(request: APIRequestContext, name: string, questions: string[]) {
  // Every question after the first is a root case, except the last one, which follows the first.
  const cases = questions.map((question, index) => ({
    case_id: `q${index + 1}`,
    question,
    expected_answer: "An answer.",
    answer_criteria: [],
    evidence_anchors: [{ document_sha256: SHA, page: 1 }],
    modality: "text",
    category: "facts",
    difficulty: "easy",
    answerable: true,
    ...(index === questions.length - 1 && index > 0 ? { parent_case_id: "q1" } : {}),
  }));
  const created = await post<{ version: { id: string } }>(request, "/evaluation-datasets", { name, source_manifest: [{ document_sha256: SHA, filename: "tiny.pdf" }], rubric: {}, cases }, 201);
  return created.version.id;
}

const body = (name: string, datasetVersionId: string, extra: Record<string, unknown> = {}) => ({
  name,
  dataset_version_id: datasetVersionId,
  repetitions: 1,
  case_concurrency: 2,
  include_followups: true,
  max_llm_calls: 500,
  judge: { prompt_version_id: seed.judge, config_version_id: seed.configVersionId },
  matrix: {
    mode: "one_factor",
    base: { index_variant_id: seed.indexVariantId, retrieval_config_version_id: seed.configVersionId, query_rewrite_prompt_version_id: seed.rewrite, answer_prompt_version_id: seed.answerA, generation_config_version_id: seed.configVersionId },
    factors: { answer_prompt_version_id: [seed.answerB] },
  },
  ...extra,
});

const createExperiment = (request: APIRequestContext, name: string, datasetVersionId: string, extra: Record<string, unknown> = {}) =>
  post<Detail>(request, "/experiments", body(name, datasetVersionId, extra), 201);

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  seed.suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  seed.kbId = (await post<{ id: string }>(request, "/knowledge-bases", { name: `e2e-experiments-${seed.suffix}` }, 201)).id;
  const response = await request.post(`/api/v1/knowledge-bases/${seed.kbId}/documents`, { multipart: { file: { name: "tiny.pdf", mimeType: "application/pdf", buffer: pdf } } });
  expect(response.status()).toBe(202);
  const uploaded = (await response.json()) as { run_id: string; version: { id: string } };
  seed.documentVersionId = uploaded.version.id;
  await waitForRun(request, uploaded.run_id, "completed", 150_000);
  seed.indexVariantId = (await get<{ items: { id: string }[] }>(request, `/knowledge-bases/${seed.kbId}/index-variants`)).items[0].id;
  const profile = (await get<{ items: { name: string; latest_version_id: string }[] }>(request, "/config-profiles")).items.find((p) => p.name === "default")!;
  seed.configVersionId = profile.latest_version_id;
  const answer = await defaultPrompt(request, "answer");
  seed.answerA = answer.default_version_id!;
  seed.answerB = (await clonePrompt(request, answer, `e2e-answer-b-${seed.suffix}`)).latest_version.id;
  seed.rewrite = (await defaultPrompt(request, "query_rewrite")).default_version_id!;
  seed.judge = (await defaultPrompt(request, "eval_judge")).default_version_id!;
  const search = await defaultPrompt(request, "search_text");
  seed.searchA = search.default_version_id!;
  seed.searchNameA = search.name;
  seed.searchB = (await clonePrompt(request, search, `e2e-search-b-${seed.suffix}`)).latest_version.id;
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
