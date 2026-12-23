// Shared seeding for the experiment stack specs: fake models only (APP_ENV=test RAG_FAKE_AI=1), no OpenAI call.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, type APIRequestContext } from "@playwright/test";
import { waitForRun } from "./runs";

const pdf = readFileSync(resolve(__dirname, "../../../backend/tests/fixtures/tiny.pdf"));
const SHA = createHash("sha256").update(pdf).digest("hex");

export type Seed = { kbId: string; documentVersionId: string; indexVariantId: string; configVersionId: string; answerA: string; answerB: string; rewrite: string; judge: string; searchA: string; searchB: string; searchNameA: string; suffix: string };
export type Detail = { id: string; status: string; planned: number; counts: Record<string, number>; variants: { id: string; label: string }[] };
type Prompt = { id: string; name: string; purpose: string; latest_version: { id: string }; default_version_id: string | null };

export const get = async <T>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
export const post = async <T>(request: APIRequestContext, path: string, data: unknown, status: number) => {
  const response = await request.post(`/api/v1${path}`, { data });
  expect(response.status(), await response.text()).toBe(status);
  return (await response.json()) as T;
};
export const defaultPrompt = async (request: APIRequestContext, purpose: string) =>
  (await get<{ items: Prompt[] }>(request, `/prompts?purpose=${purpose}&limit=200`)).items.find((prompt) => prompt.default_version_id)!;
const clonePrompt = (request: APIRequestContext, source: Prompt, name: string) => post<Prompt>(request, `/prompts/${source.id}/clone`, { name }, 201);

export async function createDataset(request: APIRequestContext, name: string, questions: string[], modalities: string[] = []) {
  // Every question after the first is a root case, except the last one, which follows the first.
  const cases = questions.map((question, index) => ({
    case_id: `q${index + 1}`,
    question,
    expected_answer: "An answer.",
    answer_criteria: [],
    evidence_anchors: [{ document_sha256: SHA, page: 1 }],
    modality: modalities[index] ?? "text",
    category: "facts",
    difficulty: "easy",
    answerable: true,
    ...(index === questions.length - 1 && index > 0 ? { parent_case_id: "q1" } : {}),
  }));
  const created = await post<{ version: { id: string } }>(request, "/evaluation-datasets", { name, source_manifest: [{ document_sha256: SHA, filename: "tiny.pdf" }], rubric: {}, cases }, 201);
  return created.version.id;
}

export const experimentBody = (seed: Seed, name: string, datasetVersionId: string, extra: Record<string, unknown> = {}) => ({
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

/** A knowledge base with tiny.pdf ingested, plus the prompt and config versions two variants need. */
export async function seedStack(request: APIRequestContext, prefix: string): Promise<Seed> {
  const seed: Seed = { kbId: "", documentVersionId: "", indexVariantId: "", configVersionId: "", answerA: "", answerB: "", rewrite: "", judge: "", searchA: "", searchB: "", searchNameA: "", suffix: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}` };
  seed.kbId = (await post<{ id: string }>(request, "/knowledge-bases", { name: `${prefix}-${seed.suffix}` }, 201)).id;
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
  return seed;
}
