// Purpose: run a real evaluation from the dataset page: "Run experiment" opens the T17 builder on the viewed saved version, the real runner executes it against a real index variant, and the dataset's Experiments tab links to the results.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait`. No OpenAI call is made.
import { expect, test } from "@playwright/test";
import { createDataset, get, seedStack, type Detail, type Seed } from "../stack/experiments";
import { noHorizontalOverflow } from "../stack/runs";

let seed: Seed;

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  seed = await seedStack(request, "e2e-dataset-run");
  await request.dispose();
});

test("dataset page launches a real experiment on its saved version and lists it with a link to the results", async ({ page, request }) => {
  const dataset = `e2e-dataset-run-${seed.suffix}-${page.viewportSize()!.width}`;
  const versionId = await createDataset(request, dataset, ["What is attention?", `What is a head? (${dataset})`]);
  const datasetId = (await get<{ items: { id: string; name: string }[] }>(request, "/evaluation-datasets?limit=200")).items.find((d) => d.name === dataset)!.id;

  await page.goto(`/evaluations/${datasetId}?kb=${seed.kbId}`);
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page).toHaveURL(/\/experiments\/new\?/);
  await expect(page.getByRole("combobox", { name: "Dataset" })).toHaveValue(datasetId);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("radio", { name: "One factor" }).click();
  await page.getByRole("combobox", { name: "Index variant", exact: true }).selectOption(seed.indexVariantId);
  await page.getByRole("combobox", { name: "Retrieval config", exact: true }).selectOption(seed.configVersionId);
  await page.getByRole("combobox", { name: "Answer prompt", exact: true }).selectOption(seed.answerA);
  await page.getByRole("combobox", { name: "Generation config", exact: true }).selectOption(seed.configVersionId);
  await page.getByRole("group", { name: "Values for Answer prompt" }).getByLabel(new RegExp(`e2e-answer-b-${seed.suffix} r1`)).check();
  await page.getByRole("button", { name: "Next" }).click();
  const name = `Dataset run ${seed.suffix}-${page.viewportSize()!.width}`;
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Preview plan" }).click();
  await page.getByRole("button", { name: "Create experiment" }).click();
  await expect(page).toHaveURL(/\/experiments\/[0-9a-f-]{36}(\?|$)/);
  const id = new URL(page.url()).pathname.split("/").pop()!;
  expect((await get<Detail & { dataset_version_id: string }>(request, `/experiments/${id}`)).dataset_version_id).toBe(versionId);

  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect.poll(async () => (await get<Detail>(request, `/experiments/${id}`)).status, { timeout: 120_000 }).toBe("completed");
  const { planned } = await get<Detail>(request, `/experiments/${id}`);
  await expect(page.getByText(`${planned} of ${planned} succeeded`)).toBeVisible();
  await page.getByRole("tab", { name: "Results" }).click();
  await expect(page.getByRole("region", { name: "Results" }).getByRole("row")).toHaveCount(planned + 1); // header + one row per result

  await page.goto(`/evaluations/${datasetId}?kb=${seed.kbId}`);
  await page.getByRole("tab", { name: "Experiments" }).click();
  const link = page.getByRole("link", { name });
  await expect(link).toHaveAttribute("href", new RegExp(`/experiments/${id}`));
  await noHorizontalOverflow(page);
  await link.click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
});
