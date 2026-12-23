// Purpose: shared step for the specs that need a model served by the stack's own llama.cpp router.
import { expect, type APIRequestContext } from "@playwright/test";

export const REPO = "CompendiumLabs/bge-small-en-v1.5-gguf";

// Purpose: the catalog id of a served model. A fresh stack has none, so the free ~37 MB REPO is downloaded (needs network); `addedId` is then the row for the caller to delete.
export async function servedModel(request: APIRequestContext): Promise<{ catalogId: string; addedId?: string }> {
  const served = async () => ((await (await request.get("/api/v1/embeddings/runtime")).json()) as { catalog_ids: string[] }).catalog_ids;
  const [existing] = await served();
  if (existing) return { catalogId: existing };
  const { revision } = (await (await request.post("/api/v1/embeddings/models", { data: { repo_id: REPO } })).json()) as { revision: string };
  const download = await request.post("/api/v1/embeddings/models/download", { data: { repo_id: REPO, revision } });
  expect(download.status(), await download.text()).toBe(202);
  const { id: addedId } = (await download.json()) as { id: string };
  await expect.poll(async () => (await served()).length, { timeout: 240_000, intervals: [2_000] }).toBeGreaterThan(0);
  return { catalogId: (await served())[0], addedId };
}
