// Purpose: Prompt Studio against the real compose stack on WEB_PORT (default 3000), desktop and mobile; no mocks.
// Prompts and versions cannot be deleted by design, so every test makes run-unique names and leaves them behind;
// tests that move a purpose's default put it back.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { compose } from "./compose";

test.describe.configure({ mode: "serial" });

type Version = { id: string; revision: number; content_hash: string; template: { system: string; user: string } };
type Prompt = { id: string; purpose: string; name: string; default_version_id: string | null; latest_version: Version };
type Purpose = { purpose: string; label: string };

const runId = `e2e-${Date.now().toString(36)}`;
const nameOf = (label: string) => `${runId}-${label}`;

const makePrompt = async (request: APIRequestContext, label: string, purpose = "answer") => {
  const response = await request.post("/api/v1/prompts", { data: { purpose, name: nameOf(label) } });
  expect(response.status()).toBe(201);
  return (await response.json()) as Prompt;
};

const versionsOf = async (request: APIRequestContext, id: string) =>
  ((await (await request.get(`/api/v1/prompts/${id}/versions`)).json()) as { items: Version[] }).items;

/** Saves `suffix` appended to the latest user template as a new revision, through the API. */
const addRevision = async (request: APIRequestContext, prompt: Prompt, suffix: string) => {
  const [latest] = await versionsOf(request, prompt.id);
  const response = await request.post(`/api/v1/prompts/${prompt.id}/versions`, {
    data: {
      template: { system: latest.template.system, user: `${latest.template.user}${suffix}` },
      parent_id: latest.id,
      expected_latest_id: latest.id,
    },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as Version;
};

const defaultOf = async (request: APIRequestContext, purpose: string) => {
  const items = ((await (await request.get("/api/v1/prompts?limit=200")).json()) as { items: Prompt[] }).items;
  return items.find((item) => item.purpose === purpose && item.default_version_id)?.default_version_id as string;
};

const putDefault = (request: APIRequestContext, purpose: string, versionId: string) =>
  request.put(`/api/v1/prompt-defaults/${purpose}`, { data: { prompt_version_id: versionId } });

const waitForApi = (request: APIRequestContext) =>
  expect
    .poll(async () => (await request.get("/api/v1/ready").catch(() => null))?.status(), { timeout: 90_000 })
    .toBe(200);

/** Narrow layouts put Editor, Preview and History in tabs; the wide layout shows them together. */
async function show(page: Page, name: "Editor" | "Preview" | "History") {
  const tab = page.getByRole("tab", { name, exact: true });
  if (await tab.isVisible()) await tab.click();
}

async function open(page: Page, prompt: Prompt) {
  await page.goto(`/prompts?prompt=${prompt.id}`);
  await expect(page.getByRole("heading", { name: new RegExp(`${prompt.name} · revision`) })).toBeVisible();
}

async function typeIntoUser(page: Page, text: string) {
  await show(page, "Editor");
  const box = page.getByLabel("User prompt");
  await box.fill(`${await box.inputValue()}${text}`);
}

test("default tree shows four purposes with a Default badge", async ({ page, request, isMobile }) => {
  test.skip(isMobile, "The tree is a select below 768; the layouts test covers it.");
  const purposes = (await (await request.get("/api/v1/prompt-purposes")).json()) as Purpose[];
  expect(purposes).toHaveLength(4);
  await page.goto("/prompts");
  for (const { label } of purposes) {
    const section = page.getByRole("region", { name: label });
    await expect(section).toBeVisible();
    await expect(section.getByText("Default", { exact: true }).first()).toBeVisible();
  }
});

test("an invalid template shows inline errors and disables Save", async ({ page, request }) => {
  const prompt = await makePrompt(request, "invalid");
  await open(page, prompt);
  await typeIntoUser(page, " {{bogus}}");
  await expect(page.getByText("Unknown variable bogus.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save revision" })).toBeDisabled();
});

test("preview shows variables, sample notice, rendered text and approximate tokens", async ({ page, request }) => {
  const prompt = await makePrompt(request, "preview");
  await open(page, prompt);
  await show(page, "Preview");
  await expect(page.getByRole("heading", { name: "Variables" })).toBeVisible();
  await expect(page.getByText(/Sample values used for:/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Rendered preview" }).locator("pre").first()).not.toBeEmpty();
  await expect(page.getByText(/\d+ tokens \(approximate\)/)).toBeVisible();
});

test("saving with a note adds a revision to History without reload", async ({ page, request }) => {
  const prompt = await makePrompt(request, "save");
  await open(page, prompt);
  await typeIntoUser(page, " Be brief.");
  await page.getByLabel("Note").fill("tightened");
  const save = page.getByRole("button", { name: "Save revision" });
  await expect(save).toBeEnabled();
  await save.click();
  await expect(page.getByRole("heading", { name: /revision 2/ })).toBeVisible();
  await show(page, "History");
  await expect(page.getByText("Revision 2", { exact: true })).toBeVisible();
  await expect(page.getByText("tightened")).toBeVisible();
  expect(await versionsOf(request, prompt.id)).toHaveLength(2);
});

test("switching away from a dirty draft asks first", async ({ page, request, isMobile }) => {
  const first = await makePrompt(request, "dirty-a");
  const second = await makePrompt(request, "dirty-b");
  await open(page, first);
  await typeIntoUser(page, " unsaved");
  if (isMobile) {
    // The select is locked while dirty; the editor offers Discard instead (docs/limitations.md).
    await expect(page.locator("#prompt-select")).toBeDisabled();
    return;
  }
  await page.getByRole("button", { name: second.name }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByText("Discard unsaved changes?")).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByLabel("User prompt")).toHaveValue(/unsaved$/);
  await page.getByRole("button", { name: second.name }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Discard changes" }).click();
  await expect(page).toHaveURL(new RegExp(`prompt=${second.id}`));
});

test("selecting two versions shows labelled diff and plain-text copy", async ({ page, request }) => {
  const prompt = await makePrompt(request, "diff");
  await addRevision(request, prompt, " Added line.");
  await open(page, prompt);
  await show(page, "History");
  await page.getByRole("checkbox", { name: "Revision 1" }).check();
  await page.getByRole("checkbox", { name: "Revision 2" }).check();
  const diff = page.getByRole("region", { name: "Version comparison" });
  await expect(diff.getByRole("heading", { name: "Revision 1 vs revision 2" })).toBeVisible();
  await expect(diff.getByText("added", { exact: true }).first()).toBeAttached();
  await diff.getByRole("button", { name: "Show as plain text" }).click();
  await expect(diff.locator("pre").last()).toContainText("Added line.");
});

test("restore creates a new revision equal to the old one", async ({ page, request }) => {
  const prompt = await makePrompt(request, "restore");
  await addRevision(request, prompt, " Changed.");
  await open(page, prompt);
  await show(page, "History");
  await page.getByRole("listitem").filter({ hasText: "Revision 1" }).getByRole("button", { name: "Restore" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Restore" }).click();
  await expect(page.getByText("Restored as revision 3")).toBeVisible();
  const [restored, , original] = await versionsOf(request, prompt.id);
  expect(restored.revision).toBe(3);
  expect(restored.content_hash).toBe(original.content_hash);
});

test("set default, clone, new variant and archive work, 409 shown inline", async ({ page, request }) => {
  const purpose = "query_rewrite";
  const original = await defaultOf(request, purpose);
  try {
    const prompt = await makePrompt(request, "lifecycle", purpose);
    await open(page, prompt);
    await show(page, "History");
    await page.getByRole("button", { name: "Set revision 1 as default" }).click();
    await expect(page.getByRole("button", { name: "Revision 1 is the default" })).toBeVisible();

    await show(page, "Editor");
    await page.getByRole("button", { name: "Archive", exact: true }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Archive" }).click();
    await expect(page.getByRole("alertdialog").getByRole("alert")).toHaveText("Choose another default first.");
    await page.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();

    await page.getByRole("button", { name: "Clone", exact: true }).click();
    await page.getByLabel("Name").fill(nameOf("lifecycle-clone"));
    await page.getByRole("dialog").getByRole("button", { name: "Clone" }).click();
    await expect(page.getByRole("heading", { name: new RegExp(`${nameOf("lifecycle-clone")} · revision 1`) })).toBeVisible();

    await page.getByRole("button", { name: "Archive", exact: true }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Archive" }).click();
    await expect(page.getByRole("button", { name: "Archive", exact: true })).toHaveCount(0);

    await page.getByRole("button", { name: "New variant" }).first().click();
    await page.getByLabel("Name").fill("Default");
    await page.getByRole("button", { name: "Create" }).click();
    await expect(page.getByRole("dialog").getByText(/exists\./)).toBeVisible();
  } finally {
    await putDefault(request, purpose, original);
  }
});

test("a stale editor save shows the conflict message", async ({ page, request }) => {
  const prompt = await makePrompt(request, "stale");
  await open(page, prompt);
  await typeIntoUser(page, " Mine.");
  await addRevision(request, prompt, " Theirs.");
  const save = page.getByRole("button", { name: "Save revision" });
  await expect(save).toBeEnabled();
  await save.click();
  await expect(page.getByRole("alert").filter({ hasText: "Someone saved a newer revision" })).toBeVisible();
});

test("the three layouts and no horizontal overflow at 390", async ({ page, request }) => {
  const prompt = await makePrompt(request, "layouts");
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, prompt);
  await expect(page.getByRole("navigation", { name: "Prompts" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "History", exact: true })).toHaveCount(0);

  await page.setViewportSize({ width: 1024, height: 768 });
  await expect(page.getByRole("navigation", { name: "Prompts" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "History", exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("#prompt-select")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Prompts" })).toHaveCount(0);
  for (const tab of ["Editor", "Preview", "History"] as const) {
    await show(page, tab);
    expect(await overflow()).toBeLessThanOrEqual(0);
  }
});

test("restart keeps edited version and default", async ({ page, request }) => {
  const purpose = "eval_judge";
  const original = await defaultOf(request, purpose);
  try {
    const prompt = await makePrompt(request, "restart", purpose);
    const edited = await addRevision(request, prompt, " Persisted.");
    expect((await putDefault(request, purpose, edited.id)).ok()).toBe(true);

    compose("restart", "api");
    await waitForApi(request);

    const versions = await versionsOf(request, prompt.id);
    expect(versions.map((version) => version.revision)).toEqual([2, 1]);
    expect(versions[0].content_hash).toBe(edited.content_hash);
    expect(await defaultOf(request, purpose)).toBe(edited.id);
    await open(page, prompt);
    await expect(page.getByLabel("User prompt")).toHaveValue(/Persisted\.$/);
  } finally {
    await putDefault(request, purpose, original);
  }
});
