// Purpose: the profile step's Embedding model drop-down lists the three kinds, explains disabled ones, and the choice reaches the snapshot and Rerun; real stack with the llama.cpp router (the embeddings service) and the test stages (APP_ENV=test RAG_TEST_STAGES=true), no OpenAI key.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { servedModel } from "./models";
import { cleanUp, nextSteps, uploadDocument, waitForRun } from "./runs";

test.describe.configure({ mode: "serial" });

const NAME = "e2e-router";
let kbId = "";
let addedId: string | undefined;
test.afterEach(async ({ request }) => {
  await cleanUp(request, kbId);
  await request.delete(`/api/v1/embeddings/connections/${NAME}`);
  if (addedId) expect((await request.delete(`/api/v1/embeddings/models/${addedId}`)).status()).toBe(204);
  addedId = undefined;
});

const api = async <T,>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
type Canonical = { canonical: { config: { effective: { embedding: { model: string } } } } };

// Purpose: OpenAI, connected-server and in-app models are grouped, an unusable one is disabled with its reason, and the chosen in-app model is frozen in the run's snapshot and prefilled by Rerun.
test("embedding model drop-down groups, disables and carries the choice", async ({ page, request }) => {
  test.setTimeout(360_000);
  await request.delete(`/api/v1/embeddings/connections/${NAME}`);
  const model = await servedModel(request);
  addedId = model.addedId;
  const catalogId = model.catalogId;
  // The router id is the model folder name: hf:<org>/<name>@<sha7> -> <org>--<name>@<sha7>.
  const created = await request.post("/api/v1/embeddings/connections", { data: { name: NAME, base_url: "http://embeddings:80/v1", model: catalogId.slice(3).replace("/", "--"), api_key: "" } });
  expect(created.status()).toBe(201);
  const up = await uploadDocument(request);
  kbId = up.kbId;
  await waitForRun(request, up.run_id, "completed");

  // Rerun of the seed run has its file in place, so the wizard can reach the profile step without a fresh upload.
  await page.goto(`/pipeline?run=${up.run_id}`);
  await page.getByRole("link", { name: "Rerun", exact: true }).click();
  await expect(page.getByRole("heading", { name: "1. Files" })).toBeVisible();
  await nextSteps(page, 3);
  const select = page.getByLabel("Embedding model");
  await expect(select.locator("optgroup")).toHaveCount(3);
  expect(await select.locator("optgroup").evaluateAll((groups) => groups.map((group) => group.getAttribute("label")))).toEqual(["OpenAI", "Connected servers", "In-app models"]);
  await expect(select.locator('optgroup[label="Connected servers"] option[value="conn:e2e-router"]')).toBeAttached();
  const openai = select.locator('option[value="text-embedding-3-small"]');
  await expect(openai).toBeDisabled();
  await expect(openai).toContainText("no API key");
  const local = select.locator(`option[value="${catalogId}"]`);
  await expect(local).toBeEnabled();
  await select.selectOption(catalogId);

  await nextSteps(page, 1);
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page).toHaveURL(/\/pipeline\?run=[0-9a-f-]{36}(&kb=[^&]+)?$/);
  const runId = new URL(page.url()).searchParams.get("run")!;
  const { snapshot_id } = await api<{ snapshot_id: string }>(request, `/pipeline-runs/${runId}`);
  expect((await api<Canonical>(request, `/snapshots/${snapshot_id}`)).canonical.config.effective.embedding.model).toBe(catalogId);

  await page.goto(`/pipeline?run=${runId}`);
  await page.getByRole("link", { name: "Rerun", exact: true }).click();
  await expect(page.getByRole("heading", { name: "1. Files" })).toBeVisible();
  await nextSteps(page, 3);
  await expect(page.getByLabel("Embedding model")).toHaveValue(catalogId);
});
