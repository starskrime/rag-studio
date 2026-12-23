// The one measured run behind docs/results.md, its screenshots and the demo recording.
// DOCS_CAPTURE is the output folder. Every ID is saved as soon as it exists, so a second start resumes and never pays twice.
import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { defaultPrompt, experimentBody, get, post, type Detail, type Seed } from "./stack/experiments";
import { noHorizontalOverflow, runStatus } from "./stack/runs";

const MODEL = "gpt-6-luna";
const EMBEDDING = "text-embedding-3-small";
const PRICING = {
  source_url: "https://developers.openai.com/api/docs/pricing",
  checked_on: "2026-12-22",
  currency: "USD",
  models: {
    [MODEL]: { input_per_1m: 0.1, output_per_1m: 0.5 },
    [EMBEDDING]: { input_per_1m: 0.02, output_per_1m: null },
    // A rehearsal on a RAG_FAKE_AI stack stores this model name with the index; unpriced, it would stop the experiment.
    ...(process.env.RAG_FAKE_AI && { "fake-embedding": { input_per_1m: 0, output_per_1m: null } }),
  },
};
const LIMITS = { max_llm_calls: 120, cost_ceiling_usd: 0.5 };
const INSTRUCTION = " Answer in at most three sentences. State the exact figure, name or setting from the sources first, then the context.";
const QUESTIONS = [
  "What is the scaled dot-product attention equation?",
  "Explain multi-head attention using Figure 2.",
  "What BLEU scores are reported for the relevant translation tasks?",
].map((question) => (process.env.RAG_FAKE_AI ? `${question} [fake-markdown]` : question)); // the fake model cites a source only for this marker

type Message = { role: string; status: string; usage: unknown; cost: unknown };
type Judge = { planned: number; pending: number; running: number; succeeded: number; failed: number; active: boolean; stopped_reason: string | null };
type Representation = { chunk_id: string; model: string | null; usage: unknown; cost: string | number | null };
type Preview = { cases: number; planned_results: number; planned_llm_calls: number; judge_calls_planned: number; estimated_cost_usd: string | number | null; errors: unknown[] };

const root = process.env.DOCS_CAPTURE!;
const folder = (name: string) => {
  mkdirSync(join(root, name), { recursive: true });
  return join(root, name);
};
const recordFile = join(folder("results"), "transformer-v1-run.json");
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- the record is plain JSON, read back by scripts/export_docs.py
const record: Record<string, any> = existsSync(recordFile) ? JSON.parse(readFileSync(recordFile, "utf8")) : {};
const save = (key: string, value: unknown) => {
  record[key] = value;
  writeFileSync(recordFile, `${JSON.stringify(record, null, 2)}\n`);
};
const once = async <T>(key: string, create: () => Promise<T>): Promise<T> => {
  if (record[key] === undefined) save(key, await create());
  return record[key] as T;
};

test.describe.configure({ mode: "serial" });

test("prepare: ingest the paper, compare two answer prompt revisions, judge, chat", async ({ request }) => {
  test.setTimeout(60 * 60_000);
  save("pricing", PRICING);
  await once("started_at", async () => new Date().toISOString());

  const configVersionId = await once("config_version_id", async () => {
    const profile = (await get<{ items: { id: string; name: string; latest_revision: number }[] }>(request, "/config-profiles")).items.find((p) => p.name === "default")!;
    const latest = (await get<{ items: { revision: number; effective: Record<string, Record<string, unknown>> }[] }>(request, `/config-profiles/${profile.id}/versions`)).items.find((v) => v.revision === profile.latest_revision)!;
    const effective = structuredClone(latest.effective);
    effective.summarization.model = effective.generation.model = effective.evaluation.judge_model = effective.retrieval.rewrite_model = MODEL;
    effective.embedding.model = EMBEDDING;
    effective.pricing = { currency: PRICING.currency, models: PRICING.models };
    // 201 for a new version, 200 when the same configuration is already the latest one.
    const response = await request.post(`/api/v1/config-profiles/${profile.id}/versions`, { data: { effective, note: "Documentation run: cheapest chat model, prices entered by hand", parent_revision: latest.revision } });
    expect(response.ok(), await response.text()).toBe(true);
    return ((await response.json()) as { id: string }).id;
  });
  const kbId = await once("kb_id", async () => (await post<{ id: string }>(request, "/knowledge-bases", { name: "Attention Is All You Need" }, 201)).id);
  const sample = await once("sample", () => post<{ run_id: string; version: { id: string } }>(request, `/knowledge-bases/${kbId}/sample-document`, {}, 202));
  // Any end state stops the wait, so a failed run is reported at once and not after 30 minutes.
  await expect.poll(() => runStatus(request, sample.run_id), { timeout: 30 * 60_000 }).toMatch(/^(completed|failed|cancelled)$/);
  expect(await runStatus(request, sample.run_id)).toBe("completed");
  const representations = (await get<{ items: Representation[] }>(request, `/pipeline-runs/${sample.run_id}/search-representations?limit=200`)).items;
  const summaries = representations.filter((item) => item.usage);
  save("ingestion", { run_id: sample.run_id, chunks: representations.length, summaries: summaries.length, summary_cost_usd: summaries.reduce((sum, item) => sum + Number(item.cost), 0) });

  const indexVariantId = await once("index_variant_id", async () => (await get<{ items: { id: string }[] }>(request, `/knowledge-bases/${kbId}/index-variants`)).items[0].id);
  expect((await request.put(`/api/v1/knowledge-bases/${kbId}/chat-variant`, { data: { index_variant_id: indexVariantId } })).ok()).toBe(true);

  const answer = await defaultPrompt(request, "answer");
  const answerA = await once("answer_prompt_a", async () => answer.default_version_id!);
  const answerB = await once("answer_prompt_b", async () => {
    const { template } = await get<{ template: { system: string; user: string } }>(request, `/prompt-versions/${answerA}`);
    return (await post<{ id: string }>(request, `/prompts/${answer.id}/versions`, { template: { ...template, system: template.system + INSTRUCTION }, parent_id: answerA, note: "Short answer, exact figure first" }, 201)).id;
  });
  await once("answer_prompt_id", async () => answer.id);
  await once("answer_prompt_b_instruction", async () => INSTRUCTION.trim());
  const datasetVersionId = await once("dataset_version_id", async () => {
    const response = await request.post("/api/v1/evaluation-datasets/import", { multipart: { seed: "transformer-v1", name: "Transformer paper v1" } });
    expect(response.ok(), await response.text()).toBe(true);
    return ((await response.json()) as { version: { id: string } }).version.id;
  });

  const seed = {
    kbId, indexVariantId, configVersionId, answerA, answerB, documentVersionId: sample.version.id,
    rewrite: (await defaultPrompt(request, "query_rewrite")).default_version_id!,
    judge: (await defaultPrompt(request, "eval_judge")).default_version_id!,
  } as Seed;
  const body = experimentBody(seed, "Answer prompt: revision 1 vs revision 2", datasetVersionId, LIMITS);
  const experimentId = await once("experiment_id", async () => {
    const preview = await post<Preview>(request, "/experiments?dry_run=true", body, 200);
    save("preview", preview);
    expect(preview.errors).toEqual([]);
    expect([preview.cases, preview.planned_results]).toEqual([24, 48]);
    expect(preview.planned_llm_calls + preview.judge_calls_planned).toBeLessThanOrEqual(LIMITS.max_llm_calls);
    expect(preview.estimated_cost_usd, "an unpriced model would make the ceiling useless").not.toBeNull();
    return (await post<Detail>(request, "/experiments", body, 201)).id;
  });
  type Experiment = Detail & { cost_so_far: unknown; budget: unknown };
  const experiment = () => get<Experiment>(request, `/experiments/${experimentId}`);
  const terminal = ["completed", "completed_with_failures", "cancelled", "budget_stopped", "failed"];
  if ((await experiment()).status === "draft") await post(request, `/experiments/${experimentId}/run`, {}, 202);
  await expect.poll(async () => terminal.includes((await experiment()).status), { timeout: 20 * 60_000, intervals: [3000] }).toBe(true);
  // Everything measured is on disk before anything is asserted, and a run that hit a limit spends nothing more.
  const saveExperiment = async () => {
    const { status, counts, budget, cost_so_far } = await experiment();
    save("experiment", { status, counts, budget, cost_so_far });
    const response = await request.get(`/api/v1/experiments/${experimentId}/export?format=json&level=cases`);
    writeFileSync(join(folder("results"), "transformer-v1.json"), `${JSON.stringify(await response.json(), null, 2)}\n`);
    return status;
  };
  expect(await saveExperiment()).toBe("completed");

  const judge = async () => (await get<{ judge: Judge }>(request, `/experiments/${experimentId}/results?view=aggregate`)).judge;
  const before = await judge();
  if (!before.active && !before.stopped_reason && before.succeeded + before.failed === 0) await post(request, `/experiments/${experimentId}/judge`, undefined, 202);
  await expect.poll(async () => { const now = await judge(); return !now.active && (now.stopped_reason !== null || now.succeeded + now.failed > 0); }, { timeout: 20 * 60_000, intervals: [3000] }).toBe(true);
  const judged = await judge();
  save("judge", judged);
  await saveExperiment();
  expect([judged.succeeded, judged.failed, judged.stopped_reason]).toEqual([judged.planned, 0, null]);

  const conversationId = await once("conversation_id", async () => (await post<{ id: string }>(request, `/knowledge-bases/${kbId}/conversations`, {}, 201)).id);
  const keys = await once("chat_keys", async () => QUESTIONS.map(() => randomUUID()));
  const answers = async () => (await get<{ items: Message[] }>(request, `/conversations/${conversationId}/messages`)).items.filter((m) => m.role === "assistant" && !["pending", "running", "streaming"].includes(m.status));
  for (let index = (await answers()).length; index < QUESTIONS.length; index++) {
    await post(request, `/conversations/${conversationId}/messages`, { content: QUESTIONS[index], idempotency_key: keys[index], config_version_id: configVersionId }, 202);
    await expect.poll(async () => (await answers()).length, { timeout: 3 * 60_000, intervals: [1000] }).toBe(index + 1);
  }

  const chat = await answers();
  save("chat", chat.map((message, index) => ({ question: QUESTIONS[index], status: message.status, usage: message.usage, cost: message.cost })));
  await once("finished_at", async () => new Date().toISOString());
  expect(chat.map((message) => message.status)).toEqual(QUESTIONS.map(() => "completed"));
});

const results = (tab = "") => `/experiments/${record.experiment_id}/results${tab}`;

// The paper may not be redistributed: zoom in on the cited box, so that the picture holds an excerpt and never a page.
async function showExcerpt(page: Page) {
  const zoomIn = page.getByRole("group", { name: "PDF preview" }).getByRole("button", { name: "Zoom in" });
  while (await zoomIn.isEnabled()) await zoomIn.click();
  const box = page.getByTestId("bbox").first();
  await expect(box).toBeVisible({ timeout: 30_000 });
  await box.evaluate((element) => element.scrollIntoView({ block: "center", inline: "center" }));
}

async function openCitation(page: Page) {
  await page.goto(`/chat?kb=${record.kb_id}&c=${record.conversation_id}`);
  await expect(page.getByRole("article", { name: "Answer" })).toHaveCount(QUESTIONS.length);
  await page.getByRole("article", { name: "Answer" }).getByRole("button", { name: /^Source S\d/ }).last().click();
  await showExcerpt(page);
}

async function comparePrompts(page: Page) {
  await page.goto(`/prompts?prompt=${record.answer_prompt_id}`);
  await page.getByRole("checkbox", { name: "Revision 1" }).check();
  await page.getByRole("checkbox", { name: "Revision 2" }).check();
  await expect(page.getByRole("heading", { name: "Revision 1 vs revision 2" })).toBeVisible();
  await page
    .getByRole("heading", { name: "Revision 1 vs revision 2" })
    .evaluate((element) => element.closest("main")!.scrollBy(0, element.getBoundingClientRect().top - 100));
}

const summarized = async (request: APIRequestContext) =>
  (await get<{ items: Representation[] }>(request, `/pipeline-runs/${record.ingestion.run_id}/search-representations?limit=200`)).items.find((item) => item.usage)!.chunk_id;

test("screenshots of the finished run", async ({ page, request }) => {
  test.setTimeout(5 * 60_000);
  const shot = async (name: string) => {
    await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
    await page.waitForTimeout(800); // charts and the PDF canvas finish drawing
    await page.screenshot({ path: join(folder("screenshots"), `${name}.png`) });
  };
  await page.goto("/overview");
  await expect(page.locator("main").getByRole("link", { name: /attention-is-all-you-need\.pdf/ }).first()).toBeVisible();
  await shot("overview");
  await page.goto(`/pipeline?run=${record.ingestion.run_id}&kb=${record.kb_id}`);
  await expect(page.locator("main").getByText(/completed/i).first()).toBeVisible();
  await shot("pipeline-explorer");
  await page.goto(`/chunks/${await summarized(request)}`);
  await expect(page.locator("main").getByText(/AI generated/).first()).toBeVisible();
  await page.getByRole("tab", { name: "AI Output" }).click();
  await showExcerpt(page);
  await shot("chunk-inspector");
  await page.goto(`/vectors?kb=${record.kb_id}`);
  await expect(page.getByRole("grid", { name: "Vector records" }).getByRole("row").nth(1)).toBeVisible();
  await shot("vector-explorer");
  await openCitation(page);
  await shot("chat-citation");
  await comparePrompts(page);
  await shot("prompt-diff");
  await page.goto(results());
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await expect(page.getByText(`${record.judge.planned}/${record.judge.planned} judged`)).toBeVisible();
  await shot("experiment-results");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(results());
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await noHorizontalOverflow(page);
  await shot("experiment-results-mobile");
});

test("demo: from a prompt revision to its evaluation and a citation", async ({ browser, baseURL }) => {
  test.setTimeout(5 * 60_000);
  const size = { width: 1280, height: 720 };
  const context = await browser.newContext({ baseURL, viewport: size, recordVideo: { dir: folder("demo"), size } });
  const page = await context.newPage();
  const pause = (seconds: number) => page.waitForTimeout(seconds * 1000);
  await comparePrompts(page);
  await pause(5);
  await page.goto(`/experiments/${record.experiment_id}`);
  await expect(page.locator("main").getByText(/completed/i).first()).toBeVisible();
  await pause(5);
  await page.goto(results());
  await expect(page.getByRole("heading", { name: "Leaderboard" })).toBeVisible();
  await pause(6);
  await page.goto(results("?tab=questions"));
  await pause(5);
  await openCitation(page);
  await pause(6);
  const video = page.video()!;
  await context.close();
  await video.saveAs(join(folder("demo"), "prompt-to-evaluation.webm"));
  await video.delete();
});
