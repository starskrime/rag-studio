// Purpose: experiment comparison against the real stack with the fake models (T18 AC11-AC13, AC16, AC17, card 1-3): leaderboard sort and filter, unavailable metrics, chart data table, question drilldown with answer, prompt and config diffs, fake judge, blind review, Markdown export, no overflow at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`. No OpenAI call is made; every number shown comes from the fake models, so only the plumbing is proven.
import { expect, test } from "@playwright/test";
import { createDataset, experimentBody, get, post, seedStack, type Detail, type Seed } from "../stack/experiments";
import { noHorizontalOverflow } from "../stack/runs";

const QUESTIONS = ["What is attention?", "Which table lists the layers?", "What is a head?"];
let seed: Seed;
let experimentId = "";
let results = "";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }, info) => {
  const request = await playwright.request.newContext({ baseURL });
  seed = await seedStack(request, "e2e-comparison");
  const width = info.project.use.viewport?.width;
  const dataset = await createDataset(request, `e2e-comparison-${seed.suffix}-${width}`, QUESTIONS, ["text", "table", "text"]);
  const created = await post<Detail>(request, "/experiments", experimentBody(seed, `Comparison ${seed.suffix}-${width}`, dataset, { include_followups: false }), 201);
  experimentId = created.id;
  await post(request, `/experiments/${experimentId}/run`, {}, 202);
  await expect
    .poll(async () => (await get<Detail>(request, `/experiments/${experimentId}`)).status, { timeout: 120_000 })
    .toBe("completed");
  results = `/experiments/${experimentId}/results`;
  await request.dispose();
});

test("the leaderboard sorts by MRR with aria-sort, filters by modality, and shows an unavailable metric with its reason", async ({ page }) => {
  await page.goto(results);
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  const mrr = page.getByRole("columnheader", { name: /MRR/ });
  await mrr.getByRole("button").click();
  await expect(mrr).toHaveAttribute("aria-sort", "ascending");
  await page.getByLabel("Modality").selectOption("table");
  await expect(page).toHaveURL(/modality=table/);
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await page.getByLabel("Modality").selectOption("");
  // every question is answerable, so correct abstention has no applicable case; no judge has run, so correctness is unavailable too
  await expect(page.locator("td[title='no_applicable_cases']").first()).toContainText("unavailable");
  await expect(page.locator("td[title='judge_not_run']").first()).toContainText("unavailable");
  await noHorizontalOverflow(page);
});

test("Show data table lists every variant under the chart", async ({ page }) => {
  await page.goto(results);
  await page.getByRole("combobox", { name: "Metric" }).selectOption("recall_at_k");
  await page.getByRole("button", { name: "Show data table" }).click();
  await expect(page.getByRole("table", { name: "Recall@K by variant" }).locator("tbody tr")).toHaveCount(2);
  await noHorizontalOverflow(page);
});

test("a question opens the comparison with the answer, prompt and config diffs", async ({ page }) => {
  await page.goto(`${results}?tab=questions`);
  await page.getByRole("button", { name: QUESTIONS[0] }).click();
  await expect(page.getByRole("heading", { name: "Answer diff" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Answer prompt diff" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Config diff" })).toBeVisible();
  // the variants differ only in the answer prompt version: its id is the one changed config key, and the cloned text is identical
  await expect(page.getByText("Same answer prompt version content")).toBeVisible();
  await expect(page.getByRole("button", { name: /prompt_version_id/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Candidates" }).first()).toBeVisible();
  await noHorizontalOverflow(page);
});

// The last question follows the first and include_followups is off, so 2 questions x 2 variants = 4 rows.
test("the fake judge runs for every succeeded row and the page counts the judged rows", async ({ page, request }) => {
  await page.goto(results);
  await page.getByRole("button", { name: "Run judge" }).click();
  await expect(page.getByText("4/4 judged")).toBeVisible({ timeout: 90_000 });
  const aggregate = await get<{ judge: { succeeded: number; planned: number } }>(request, `/experiments/${experimentId}/results?view=aggregate`);
  expect(aggregate.judge).toMatchObject({ succeeded: 4, planned: 4 });
  await noHorizontalOverflow(page);
});

test("the Review tab is blind until Reveal, and a saved score is relabelled human", async ({ page }) => {
  await page.goto(`${results}?tab=review`);
  await expect(page.getByRole("heading", { name: /Variant [AB], repetition 1/ })).toBeVisible();
  await page.getByRole("button", { name: "Reveal" }).click();
  await expect(page.getByRole("heading", { name: /Variant [AB]/ })).toHaveCount(0);
  await page.getByLabel("0 wrong").check();
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByRole("group", { name: /correctness: now 0\/2 human/ })).toBeVisible();
  await noHorizontalOverflow(page);
});

test("the Markdown export carries the dataset hash and no ranking or significance wording", async ({ page, request }) => {
  const aggregate = await get<{ dataset_hash: string }>(request, `/experiments/${experimentId}/results?view=aggregate`);
  await page.goto(results);
  await page.getByLabel("Export format").selectOption("markdown");
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Export" }).click()]);
  const { readFile } = await import("node:fs/promises");
  const text = await readFile((await download.path())!, "utf8");
  expect(text).toContain(aggregate.dataset_hash);
  expect(text).not.toMatch(/best|winner|significant/i);
  await noHorizontalOverflow(page);
});
