// Purpose: UI-state tests using page.route; they prove what the finished-run summary shows and hides, not backend behavior.
import { expect, test, type Page } from "@playwright/test";

const fulfill = (body: unknown, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const AT = "2026-12-25T00:00:00Z";

const COUNTS: Record<string, Record<string, number | null>> = {
  upload: {},
  partition: { elements: 40, pages: 3, images: 2, tables: 1 },
  chunk: { chunks: 12 },
  classify: {},
  summarize: { total: 12, skipped_text_only: 9, ai_completed: 2, cache_hits: 1, failed: 0, input_tokens: 1500, output_tokens: 250, cost: 0.0123 },
  prepare_documents: { eligible: 12, skipped: 0, failed: 0 },
  embed: { texts: 8, reused: 4, tokens_estimated: 900 },
  index: { upserted: 13 },
  validate: { expected: 13, found: 13 },
};

const stage = (name: string, patch: object = {}) => ({
  id: `s-${name}`, stage: name, attempt: 1, status: "completed", counts: COUNTS[name], artifact_refs: null, started_at: AT, finished_at: AT, duration_ms: 10_000, error: null, ...patch,
});
const finished = (patch: Record<string, object> = {}) => Object.keys(COUNTS).map((name) => stage(name, patch[name]));

/** Serves run r1 with the given status and stage rows; `stages` is called per request, so a test can change the answer. */
async function openRun(page: Page, status: string, stages: () => unknown[]) {
  const run = {
    id: "r1", document_id: "d1", document_version_id: "v1", filename: "paper.pdf", version_number: 1, snapshot_id: "n1", snapshot_hash: "h", status, attempt: 1, cancel_requested: false, created_at: AT, started_at: AT, finished_at: AT, error: null,
  };
  const doc = {
    id: "d1", knowledge_base_id: "k1", filename: "paper.pdf", format: "pdf", checksum: "c", size_bytes: 2048, page_count: 3, source_uri: "s", status: "ready", active_version_id: "v1", version_count: 1, latest_version: null, latest_run: run, created_at: AT, updated_at: AT, versions: [],
  };
  const kb = { id: "k1", name: "Papers", description: "", document_count: 1, created_at: AT, updated_at: AT };
  await page.route("**/api/v1/**", (route) => route.fulfill(fulfill({ items: [], total: 0 })));
  await page.route("**/api/v1/knowledge-bases", (route) => route.fulfill(fulfill([kb])));
  await page.route("**/api/v1/knowledge-bases/k1", (route) => route.fulfill(fulfill(kb)));
  await page.route("**/api/v1/documents/d1", (route) => route.fulfill(fulfill(doc)));
  await page.route("**/api/v1/pipeline-runs/r1", (route) => route.fulfill(fulfill(run)));
  await page.route("**/api/v1/pipeline-runs/r1/stages", (route) => route.fulfill(fulfill(stages())));
  await page.goto("/pipeline?run=r1");
  return run;
}

const card = (page: Page, label: string) => page.getByRole("main").getByText(label, { exact: true }).locator("..");
const title = (page: Page) => page.getByRole("heading", { name: "Document ingested successfully" });

test("a finished run shows every total of that run without a click, and the button opens its chat", async ({ page }) => {
  // The failed first attempt of embed has no duration and must not hide or change the total.
  await openRun(page, "completed", () => [stage("embed", { id: "old", status: "failed", counts: null, duration_ms: null }), ...finished({ embed: { attempt: 2 } })]);
  await expect(title(page)).toBeVisible();
  await expect(card(page, "Document size")).toContainText("2.0 KB");
  await expect(card(page, "Elements")).toContainText("40");
  await expect(card(page, "Chunks")).toContainText("12");
  await expect(card(page, "Summaries")).toContainText("3");
  await expect(card(page, "Summaries")).toContainText("1 reused, 9 text-only chunks skipped");
  await expect(card(page, "Embeddings")).toContainText("12");
  await expect(card(page, "Elements")).toContainText("Partitions of the document");
  // Embed counts cover its last attempt, so the card says so.
  await expect(card(page, "Embeddings")).toContainText("4 reused; last attempt only");
  // The index also holds another document's record: the number is this document's own.
  await expect(card(page, "Indexed records")).toHaveText("Indexed records12Of this document; 13 in the whole index");
  await expect(card(page, "AI tokens")).toContainText("1,750");
  await expect(card(page, "AI tokens")).toContainText("failed calls not counted");
  await expect(card(page, "AI tokens")).toContainText("$0.0123");
  await expect(card(page, "Processing time")).toContainText("1 min 30 s");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  const chat = page.getByRole("link", { name: "Go to Chat Playground" });
  await expect(chat).toHaveAttribute("href", "/chat?kb=k1");
  await chat.click();
  await expect(page).toHaveURL(/\/chat\?kb=k1/);
});

test("a count the run did not report reads unavailable and an unknown cost is not shown", async ({ page }) => {
  await openRun(page, "completed", () => finished({ summarize: { counts: { ...COUNTS.summarize, cost: null } }, embed: { counts: null }, index: { counts: {} } }));
  await expect(card(page, "AI tokens")).toContainText("1,750");
  await expect(card(page, "AI tokens")).not.toContainText("$");
  await expect(card(page, "Embeddings")).toHaveText("Embeddingsunavailable");
  await expect(card(page, "Indexed records")).toHaveText("Indexed recordsunavailable");
});

for (const status of ["failed", "cancelled"]) {
  test(`a ${status} run shows no success summary`, async ({ page }) => {
    await openRun(page, status, () => finished({ validate: { status, duration_ms: null } }));
    await expect(card(page, "Elements")).toContainText("40");
    await expect(title(page)).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Go to Chat Playground" })).toHaveCount(0);
  });
}

test("stage rows that lag behind the finished run are fetched again until they are final", async ({ page }) => {
  let calls = 0;
  await openRun(page, "completed", () => (++calls === 1 ? finished({ index: { status: "running", counts: null, duration_ms: null } }) : finished()));
  await expect(card(page, "Indexed records")).toContainText("12");
});

test("a run that finishes on screen is announced, one opened from the history is not", async ({ page }) => {
  const announced = page.getByRole("status").filter({ hasText: "Document ingested successfully" });
  const run = await openRun(page, "running", () => finished());
  await expect(card(page, "Elements")).toContainText("40");
  await expect(title(page)).toHaveCount(0);
  await page.route("**/api/v1/pipeline-runs/r1", (route) => route.fulfill(fulfill({ ...run, status: "completed" })));
  await expect(title(page)).toBeVisible();
  await expect(announced).toHaveCount(1);
  await page.reload();
  await expect(title(page)).toBeVisible();
  await expect(announced).toHaveCount(0);
});

test("the finish brings the summary into view, without the event stream, and keeps the chosen stage", async ({ page }) => {
  // The mocked event stream never opens, so only the polling can bring the final state.
  const run = await openRun(page, "running", () => finished());
  const embed = page.getByRole("button", { name: /^Embed/ });
  await embed.click();
  await expect(page).toHaveURL(/stage=embed/);
  const elements = card(page, "Elements");
  await page.setViewportSize({ width: page.viewportSize()!.width, height: 420 });
  await page.mouse.move(page.viewportSize()!.width / 2, 300);
  await page.mouse.wheel(0, 3000);
  await expect(elements).not.toBeInViewport();
  await page.route("**/api/v1/pipeline-runs/r1", (route) => route.fulfill(fulfill({ ...run, status: "completed" })));
  await expect(title(page)).toBeInViewport({ ratio: 1 });
  await expect(page).toHaveURL(/stage=embed/);
  await expect(embed).toHaveAttribute("aria-current", "step");
});
