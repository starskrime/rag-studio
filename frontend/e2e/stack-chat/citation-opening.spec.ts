// Purpose: the Chat Playground against the real stack with the fake models (T15 AC1-AC3): conversations, streaming, citation chips opening the PDF page with a box, retry, recovery, sanitized rendering and the inspector, at 1440/1024/390.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200 ./start.sh -d --wait` (RAG_TEST_STAGES off). No OpenAI call is made.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { noHorizontalOverflow, waitForRun } from "../stack/runs";

const pdf = readFileSync(resolve(__dirname, "../../../backend/tests/fixtures/tiny.pdf"));
const seed = { kbId: "" };
type Citation = { source_id: string; primary_page: number | null; bbox_frac: unknown[] };
type ApiMessage = { id: string; role: string; status: string; content: string; citations: Citation[] };

const api = async <T>(request: APIRequestContext, path: string) => (await (await request.get(`/api/v1${path}`)).json()) as T;
const messagesOf = async (request: APIRequestContext, conversation: string) => (await api<{ items: ApiMessage[] }>(request, `/conversations/${conversation}/messages`)).items;
const newConversation = async (request: APIRequestContext, title: string) =>
  ((await (await request.post(`/api/v1/knowledge-bases/${seed.kbId}/conversations`, { data: { title } })).json()) as { id: string }).id;
const chatUrl = (conversation: string) => `/chat?kb=${seed.kbId}&c=${conversation}`;
const ask = async (page: Page, text: string) => {
  await page.getByLabel("Message").fill(text);
  await page.getByRole("button", { name: "Send", exact: true }).click();
};
const answers = (page: Page) => page.getByRole("article", { name: "Answer" });
// Screenshots for T20; the chat project runs in one go because Playwright empties test-results at the start of each run.
const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/screenshots/${name}-${page.viewportSize()!.width}.png` });
// Below 1280 the conversation list is a drawer and the three panes are tabs.
const openList = async (page: Page) => {
  if (page.viewportSize()!.width >= 1280) return;
  await expect(page.getByRole("dialog")).toHaveCount(0); // a drawer or dialog that is still closing would detach the buttons under the click
  await page.getByRole("button", { name: "Conversations", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Conversations" })).toBeVisible();
};
const openPane = (page: Page, name: "chat" | "sources" | "inspector") => page.getByRole("tab", { name: new RegExp(`^${name}$`, "i") }).click();

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  seed.kbId = ((await (await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-chat-${id}` } })).json()) as { id: string }).id;
  const response = await request.post(`/api/v1/knowledge-bases/${seed.kbId}/documents`, { multipart: { file: { name: "tiny.pdf", mimeType: "application/pdf", buffer: pdf } } });
  expect(response.status()).toBe(202);
  await waitForRun(request, ((await response.json()) as { run_id: string }).run_id, "completed", 150_000);
  const variant = (await api<{ items: { id: string }[] }>(request, `/knowledge-bases/${seed.kbId}/index-variants`)).items[0];
  expect((await request.put(`/api/v1/knowledge-bases/${seed.kbId}/chat-variant`, { data: { index_variant_id: variant.id } })).ok()).toBe(true);
  await request.dispose();
});

test.afterAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  await request.delete(`/api/v1/knowledge-bases/${seed.kbId}`);
  await request.dispose();
});

test("create, rename and delete a conversation", async ({ page }) => {
  await page.goto(`/chat?kb=${seed.kbId}`);
  await expect(page.getByText("Select or start a conversation")).toBeVisible();
  await openList(page);
  await page.getByRole("button", { name: "New", exact: true }).click();
  await page.getByLabel("Title").fill("First chat");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/[?&]c=/);
  await expect(page.getByText("Ask the first question")).toBeVisible();
  await noHorizontalOverflow(page);
  await shot(page, "chat-empty");

  await openList(page);
  await page.getByRole("button", { name: "Rename First chat" }).click();
  await page.getByLabel("Conversation title").fill("Renamed chat");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: /^Renamed chat/ })).toBeVisible();

  await page.getByRole("button", { name: "Delete Renamed chat" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Renamed chat/ })).toHaveCount(0);
  await expect(page).not.toHaveURL(/[?&]c=/);
});

test("streams a Markdown answer, opens a cited page with a box, keeps the source after reload and fills the inspector", async ({ page, request }) => {
  const conversation = await newConversation(request, "Streaming");
  await page.goto(chatUrl(conversation));
  await ask(page, "[fake-slow] [fake-markdown] what is attention?");
  // The first delta is on screen while the answer is still streaming (no buffering through Next and Compose).
  await expect(answers(page).getByText("Results:")).toBeVisible();
  await expect(page.getByText("● Streaming")).toBeVisible();
  await expect(page.getByText("● Ready")).toBeVisible({ timeout: 30_000 });
  await expect(answers(page).locator("table")).toBeVisible();
  await expect(answers(page).locator(".katex").first()).toBeVisible();
  await shot(page, "chat-answer");

  const [, answer] = await messagesOf(request, conversation);
  const citation = answer.citations.find((c) => c.source_id === "S1")!;
  expect(citation.primary_page).not.toBeNull();
  expect(citation.bbox_frac.length).toBeGreaterThan(0);
  await page.getByRole("button", { name: /^Source S1/ }).click();
  const viewer = page.getByRole("group", { name: "PDF preview" });
  const opened = async () => {
    await expect(viewer.getByLabel("Page")).toHaveValue(String(citation.primary_page));
    await expect(viewer.getByTestId("bbox").first()).toBeVisible();
  };
  await opened();
  await expect(page).toHaveURL(/source=S1/);
  await noHorizontalOverflow(page);
  await shot(page, "chat-citation");
  await page.reload();
  await expect(page).toHaveURL(/source=S1/);
  await opened();

  await openPane(page, "inspector");
  await expect(page.getByText(/^Candidates \(\d+\)$/)).toBeVisible();
  await expect(page.getByText(/Distance by cosine/)).toBeVisible();
  await expect(page.getByText("Selected context")).toBeVisible();
  for (const text of ["Answer prompt", "Model and parameters", "Answer tokens", "First token", "Total"]) await expect(page.getByText(text, { exact: true }).first()).toBeVisible();
  await expect(page.getByText("unavailable (no price configured)")).toBeVisible();
  await noHorizontalOverflow(page);
  await shot(page, "chat-inspector");
});

test("an unknown source id renders as an inert invalid chip", async ({ page, request }) => {
  const conversation = await newConversation(request, "Invalid chip");
  await page.goto(chatUrl(conversation));
  await ask(page, "[fake-cite-unknown] what is attention?");
  await expect(page.getByText("S9 invalid")).toBeVisible();
  await expect(page.getByRole("button", { name: /^Source S9/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Source S1/ })).toBeVisible();
});

test("a dropped event stream recovers without a duplicate user message", async ({ page, request }) => {
  const conversation = await newConversation(request, "Dropped stream");
  let dropped = false;
  await page.route("**/api/v1/conversations/*/messages/*/events", (route) => {
    if (dropped) return route.continue();
    dropped = true;
    return route.abort();
  });
  await page.goto(chatUrl(conversation));
  await ask(page, "[fake-slow] [fake-markdown] drop the stream");
  await expect.poll(() => dropped).toBe(true);
  // The answer is generated server side whatever the client sees; a reload reopens the stream or shows the stored row.
  await expect.poll(async () => (await messagesOf(request, conversation)).at(-1)?.status, { timeout: 30_000 }).toBe("completed");
  await page.reload();
  await expect(answers(page).getByText("Results:")).toBeVisible();
  await expect(page.getByText("● Ready")).toBeVisible();
  expect(await messagesOf(request, conversation)).toHaveLength(2);
});

test("a failed answer keeps its partial text and Retry completes it", async ({ page, request }) => {
  const conversation = await newConversation(request, "Retry");
  await page.goto(chatUrl(conversation));
  // The fake fails once per distinct prompt text, so the question is unique per run.
  await ask(page, `[fake-fail-once] [fake-markdown] retry ${Date.now()}`);
  const failure = answers(page).getByRole("alert");
  await expect(failure).toBeVisible({ timeout: 30_000 });
  await expect(answers(page)).toContainText("Results:");
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(failure).toHaveCount(0, { timeout: 30_000 });
  await expect(answers(page).locator("table")).toBeVisible();
  const messages = await messagesOf(request, conversation);
  expect(messages.filter((m) => m.role === "user")).toHaveLength(1);
  expect(messages.at(-1)!.status).toBe("completed");
});

test("two conversations keep separate histories", async ({ page, request }) => {
  const [one, two] = [await newConversation(request, "History one"), await newConversation(request, "History two")];
  await page.goto(chatUrl(one));
  await ask(page, "question for the first conversation");
  await expect(page.getByText("● Ready")).toBeVisible({ timeout: 30_000 });
  await page.goto(chatUrl(two));
  await expect(page.getByText("Ask the first question")).toBeVisible();
  await expect(page.getByText("question for the first conversation")).toHaveCount(0);
  await page.goto(chatUrl(one));
  await expect(page.getByText("question for the first conversation")).toBeVisible();
});

test("malicious Markdown in an answer is not executed", async ({ page, request }) => {
  const conversation = await newConversation(request, "Hostile");
  await page.goto(chatUrl(conversation));
  await ask(page, "[fake-markdown] hostile");
  await expect(page.getByText("● Ready")).toBeVisible({ timeout: 30_000 });
  // Serve a hostile stored answer: script, event-handler image, javascript: link and a raw iframe.
  const hostile = "<script>window.__pwned=1</script><img src=x onerror=window.__pwned=1><iframe src=javascript:window.__pwned=1></iframe>\n\n[click](javascript:window.__pwned=1)\n\n![x](https://evil.invalid/x.png)";
  await page.route(`**/api/v1/conversations/${conversation}/messages?*`, async (route) => {
    const body = await (await route.fetch()).json();
    for (const item of body.items) if (item.role === "assistant") item.content = hostile;
    await route.fulfill({ json: body });
  });
  await page.reload();
  await expect(answers(page)).toBeVisible();
  await expect(answers(page).locator("script, img, iframe, a[href^='javascript']")).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
});
