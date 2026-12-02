// Purpose: the Questions drilldown, comparison diffs, Review tab and judge controls from mocked API responses (hand-written bodies, not measurements).
import { expect, test, type Page, type Route } from "@playwright/test";
import { noHorizontalOverflow } from "../stack/runs";
import { aggregate, detail, ok } from "./results-fixtures";

const blind = { va: "Variant B", vb: "Variant A", vc: "Variant C" };
const agg = (judge: Record<string, unknown> = {}) => ({
  ...aggregate,
  judge: { ...aggregate.judge, ...judge },
  variants: aggregate.variants.map((v) => ({ ...v, blind_label: blind[v.variant_id as keyof typeof blind] })),
});
const judgment = (correctness: { score: number; source: string }) => ({
  id: "j1", status: "succeeded", prompt_version_id: "pv9", requested_model: "gpt-judge", returned_model: "gpt-judge-2",
  output: { parsed: { criteria_met: [true, false], correctness: 2, faithfulness: 1, unsupported_claims: ["claim x"], abstained: false, rationale: "Mostly right." }, raw_text: null },
  usage: { total_tokens: 10 }, cost_usd: "0.001", error_code: null, error_message: null,
  scores: { abstained: false, cost_usd: "0.001", correctness, faithfulness: { score: 1, source: "judge" } },
  reviews: correctness.source === "human" ? [{ id: "r1", judgment_id: "j1", correctness: correctness.score, faithfulness: null, note: "", created_at: "2026-01-01T00:00:00Z" }] : [],
});
const rep = (extra: Record<string, unknown>) => ({ repetition: 1, status: "succeeded", attempt: 1, error: null, answer: null, candidates: [], citations: [], judgments: [], usage: null, cost_usd: null, total_ms: 900, ...extra });
const drill = (correctness = { score: 2, source: "judge" }) => ({
  experiment_id: "e1",
  case: { case_id: "c1", question: "What is attention?", expected_answer: "A weighting", answer_criteria: ["mentions weights", "mentions softmax"], evidence_anchors: [{ page: 3 }], modality: "text", category: "definition", answerable: true },
  variants: [
    { variant_id: "va", label: "Dense", blind_label: blind.va, snapshot_ids: { ingestion: "si-a", retrieval: "sr-a", generation: "sg-a", judge: "sj" }, repetitions: [rep({
      answer: "Attention weights values.\nIt uses softmax. [S1]",
      candidates: [{ rank: 1, chunk_id: "chunk-aaaaaaaa", distance: 0.1, hit: true, match_basis: "bbox_overlap" }, { rank: 2, chunk_id: "chunk-bbbbbbbb", distance: 0.2, hit: false, match_basis: null }],
      citations: [{ valid: true, source_id: "S1", chunk_id: "chunk-aaaaaaaa", document_id: "d1", filename: "paper.pdf", pages: [3], marker_spans: [[30, 34]], bbox_frac: [{ element_id: "el1", page: 3, x0: 0.1, y0: 0.1, x1: 0.5, y1: 0.2 }] }, { valid: false, source_id: "S9", code: "unknown_source_id", marker_spans: [] }],
      judgments: [judgment(correctness)],
    })] },
    { variant_id: "vb", label: "Hybrid", blind_label: blind.vb, snapshot_ids: { ingestion: "si-b", retrieval: "sr-b", generation: "sg-b", judge: "sj" }, repetitions: [rep({ answer: "Attention weights values.\nIt uses dot products. [S1]" })] },
    { variant_id: "vc", label: "Raw text", blind_label: blind.vc, snapshot_ids: { ingestion: "si-a", retrieval: "sr-a", generation: "sg-a", judge: "sj" }, repetitions: [rep({ status: "failed", attempt: 3, error: { code: "generation_failed", message: "Model timed out" } })] },
  ],
});
const snap = (id: string, temperature: number, system: string) => ({ id, kind: "generation", hash: id, created_at: "", canonical: { config: { effective: { generation: { temperature, top_k: 5 } } }, prompts: { answer: { hash: system, template: { system, user: "Q: {question}" } } } } });
const cell = (variant_id: string) => ({ variant_id, repetitions_succeeded: 1, recall_at_k: 0.5, reciprocal_rank: 1, correctness: 1, faithfulness: 0.5, abstained: false, failed: 0 });

async function mock(page: Page, opts: { status?: string; judge?: Record<string, unknown>; drilldown?: () => unknown; aggregate?: () => unknown } = {}) {
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail(opts.status ?? "completed")));
  await page.route("**/api/v1/experiments/e1/results?*", (route: Route) => {
    const view = new URL(route.request().url()).searchParams.get("view");
    if (view === "cases") return ok(route, { items: [{ case_id: "c1", position: 0, question: "What is attention?", modality: "text", category: "definition", answerable: true, cells: ["va", "vb", "vc"].map(cell) }], total: 1, page: 1, page_size: 20 });
    return ok(route, opts.aggregate ? opts.aggregate() : agg(opts.judge));
  });
  await page.route("**/api/v1/experiments/e1/results/cases/c1", (route) => ok(route, opts.drilldown ? opts.drilldown() : drill()));
  await page.route("**/api/v1/snapshots/*", (route) => {
    const id = route.request().url().split("/").pop()!;
    if (id.startsWith("si-")) return ok(route, { ...snap(id, 0, ""), kind: "ingestion", canonical: { config: { effective: { chunking: { size: id === "si-b" ? 800 : 500 } } }, prompts: {} } });
    return ok(route, id === "sg-b" ? snap(id, 0.7, "Answer briefly.") : snap(id, 0, "Answer from sources."));
  });
  await page.route("**/api/v1/documents/d1", (route) => ok(route, { id: "d1", knowledge_base_id: "kb1", filename: "paper.pdf", format: "pdf", checksum: "x", size_bytes: 10, page_count: 9, source_uri: null, status: "ready", active_version_id: "dv1", version_count: 1, latest_version: { id: "dv1", version_number: 1, status: "ready" }, latest_run: null, created_at: "", versions: [] }));
  await page.route("**/api/v1/documents/d1/file", (route) => route.fulfill({ status: 404, body: "" }));
}

test("a question opens the two-variant comparison with answer, prompt and config diffs, candidate flags and citations", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results?tab=questions");
  await page.getByRole("button", { name: "What is attention?" }).click();
  await expect(page.getByText("Expected answer: A weighting")).toBeVisible();
  await expect(page.getByText("It uses softmax").first()).toBeVisible();
  // the answer diff marks the changed row for screen readers
  await expect(page.locator("table span.sr-only", { hasText: /^added$/ }).first()).toBeAttached();
  await expect(page.locator("table span.sr-only", { hasText: /^removed$/ }).first()).toBeAttached();
  await expect(page.getByRole("heading", { name: "Answer prompt diff" })).toBeVisible();
  await expect(page.getByText("Answer briefly.").first()).toBeVisible();
  // the config diff lists the changed key only
  await expect(page.getByText("generation.temperature")).toBeVisible();
  await expect(page.getByText("generation.top_k")).toHaveCount(0);
  // an ingestion-only change (chunking) is part of the config diff too
  await expect(page.getByText("ingestion.chunking.size")).toBeVisible();
  const rows = page.getByRole("row", { name: /chunk-aa/ });
  await expect(rows).toContainText("covers an anchor");
  await expect(rows).toContainText("bbox_overlap");
  await expect(page.getByRole("row", { name: /chunk-bb/ })).toContainText("covers no anchor");
  await expect(page.getByText("S9 invalid (unknown_source_id)")).toBeVisible();
  await expect(page.getByText("Prompt version pv9; model gpt-judge-2")).toBeVisible();
  await expect(page.getByText("correctness: 2/2")).toBeVisible();
  await noHorizontalOverflow(page);
});

test("a valid citation opens the PDF viewer on the cited page", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results?tab=questions&case=c1");
  await page.getByRole("button", { name: /S1 valid: paper.pdf, page 3/ }).click();
  await expect(page.getByRole("group", { name: "PDF preview" })).toBeVisible();
  await expect(page.getByRole("spinbutton", { name: /Page/ })).toHaveValue("3");
});

test("a failed variant row shows its error code, message and attempt", async ({ page }) => {
  await mock(page);
  await page.goto("/experiments/e1/results?tab=questions&case=c1");
  await page.getByLabel("Right variant").selectOption({ label: "Raw text" });
  const alert = page.getByRole("alert").filter({ hasText: "generation_failed" });
  await expect(alert).toContainText("Model timed out");
  await expect(alert).toContainText("attempt 3");
});

test("the Review tab is blind until Reveal and saving a score sends only that field then relabels it human", async ({ page }) => {
  let saved = false;
  let body: unknown = null;
  await mock(page, { drilldown: () => drill(saved ? { score: 0, source: "human" } : { score: 2, source: "judge" }) });
  await page.route("**/api/v1/judgments/j1/reviews", async (route) => {
    body = route.request().postDataJSON();
    saved = true;
    await ok(route, { review: {}, scores: {} }, 201);
  });
  await page.goto("/experiments/e1/results?tab=review");
  await expect(page.getByRole("heading", { name: /Variant B, repetition 1/ })).toBeVisible();
  await expect(page.getByText("Dense")).toHaveCount(0);
  await page.getByRole("button", { name: "Reveal" }).click();
  await expect(page.getByRole("heading", { name: /Dense, repetition 1/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save review" })).toBeDisabled();
  await page.getByLabel("0 wrong").check();
  await page.getByRole("button", { name: "Save review" }).click();
  await expect(page.getByRole("group", { name: /correctness: now 0\/2 human/ })).toBeVisible();
  expect(body).toEqual({ correctness: 0 });
  await noHorizontalOverflow(page);
});

test("Run judge is disabled with a reason until the experiment finishes and while judging, and polling stops at zero pending", async ({ page }) => {
  await mock(page, { status: "running" });
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("button", { name: "Run judge" })).toBeDisabled();
  await expect(page.getByText("The experiment has not finished")).toBeVisible();

  await page.unrouteAll({ behavior: "ignoreErrors" });
  let calls = 0;
  await mock(page, { aggregate: () => agg(++calls < 3 ? { pending: 2, running: 0, active: true, planned: 8, succeeded: 6 } : { pending: 0, running: 0, planned: 8, succeeded: 8 }) });
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("button", { name: "Run judge" })).toBeDisabled();
  await expect(page.getByText("The judge is running")).toBeVisible();
  await expect(page.getByText("● Processing")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run judge" })).toBeEnabled({ timeout: 10_000 });
  const settled = calls;
  await page.waitForTimeout(2600);
  expect(calls).toBe(settled);
  await expect(page.getByRole("list", { name: "Judge progress per variant" }).getByRole("listitem")).toHaveCount(3);
});

test("pending rows left by a budget stop are not judging: the button is enabled and the page does not poll", async ({ page }) => {
  let calls = 0;
  await mock(page, { aggregate: () => { calls += 1; return agg({ pending: 3, running: 0, active: false, planned: 8, succeeded: 5, stopped_reason: "max_llm_calls" }); } });
  await page.goto("/experiments/e1/results");
  await expect(page.getByRole("button", { name: "Run judge" })).toBeEnabled();
  const settled = calls;
  await page.waitForTimeout(2600);
  expect(calls).toBe(settled);
});

test("failed judgments change the button to Retry and the click posts to the judge route", async ({ page }) => {
  let posted = false;
  await mock(page, { judge: { failed: 1, succeeded: 7, planned: 8 } });
  await page.route("**/api/v1/experiments/e1/judge", async (route) => { posted = true; await ok(route, agg(), 202); });
  await page.goto("/experiments/e1/results");
  await page.getByRole("button", { name: "Retry failed judgments" }).click();
  await expect.poll(() => posted).toBe(true);
});
