// Purpose: Configuration Studio against the real compose stack on WEB_PORT (default 3000), desktop and mobile; no mocks.
// Profiles and versions are never deleted, so every test makes run-unique profile names and leaves them behind.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { compose } from "./compose";

test.describe.configure({ mode: "serial" });

type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any -- the effective config is schema-driven JSON
type Profile = { id: string; name: string; latest_revision: number };
type Version = { id: string; revision: number; effective: Json; note: string | null };

const runId = `e2e-${Date.now().toString(36)}`;
let counter = 0;
const nameOf = (label: string) => `${runId}-${label}-${++counter}`;

const makeProfile = async (request: APIRequestContext, label: string) => {
  const response = await request.post("/api/v1/config-profiles", { data: { name: nameOf(label) } });
  expect(response.status()).toBe(201);
  return (await response.json()) as Profile;
};

const versionsOf = async (request: APIRequestContext, id: string) =>
  ((await (await request.get(`/api/v1/config-profiles/${id}/versions`)).json()) as { items: Version[] }).items;

/** Appends a revision that sets `chunking.max_characters`, through the API. */
const saveMax = async (request: APIRequestContext, profile: Profile, max: number, parent: number, note: string) => {
  const [latest] = await versionsOf(request, profile.id);
  const response = await request.post(`/api/v1/config-profiles/${profile.id}/versions`, {
    data: { effective: { ...latest.effective, chunking: { ...latest.effective.chunking, max_characters: max } }, note, parent_revision: parent },
  });
  expect(response.status()).toBe(201);
  return (await response.json()) as Version;
};

const waitForApi = (request: APIRequestContext) =>
  expect
    .poll(async () => (await request.get("/api/v1/ready").catch(() => null))?.status(), { timeout: 90_000 })
    .toBe(200);

const open = async (page: Page, profile: Profile, revision?: number) => {
  await page.goto(`/configuration?profile=${profile.id}${revision ? `&revision=${revision}` : ""}`);
  await expect(page.getByRole("heading", { name: new RegExp(`${profile.name} · revision`) })).toBeVisible();
};

/** Narrow layouts put Form, History and Compare in tabs; the wide layout shows them together. */
async function show(page: Page, name: "Form" | "History" | "Compare") {
  const tab = page.getByRole("tab", { name, exact: true });
  if (await tab.isVisible()) await tab.click();
}

// Labels carry a unit and a badge, so fields are found by the id the form derives from the config path.
/** The form shows one group at a time; open the tab of the group a field lives in. */
// A tab with issues is named "<title> N to fix", so match the title at the start.
const showGroup = (page: Page, title: string) => page.getByRole("tab", { name: new RegExp(`^${title}( |$)`) }).click();
const field = (page: Page, path: string) => page.locator(`[id="cfg-${path}"]`);
const saveButton = (page: Page) => page.getByRole("button", { name: "Save new revision" });

test("schema form shows effective defaults for every group", async ({ page, request }) => {
  const schema = (await (await request.get("/api/v1/config-schema")).json()) as { groups: { title: string }[]; defaults: Json };
  const profile = await makeProfile(request, "defaults");
  await open(page, profile);
  for (const group of schema.groups) {
    await showGroup(page, group.title);
    await expect(page.getByRole("group", { name: group.title, exact: true })).toBeVisible();
  }
  await showGroup(page, "Chunking");
  await expect(field(page, "chunking.max_characters")).toHaveValue(String(schema.defaults.chunking.max_characters));
  await expect(field(page, "chunking.new_after_n_chars")).toHaveValue(String(schema.defaults.chunking.new_after_n_chars));
});

test("an invalid value shows an inline error and disables Save", async ({ page, request }) => {
  const profile = await makeProfile(request, "invalid");
  await open(page, profile);
  await showGroup(page, "Chunking");
  await field(page, "chunking.max_characters").fill("0");
  await expect(page.getByRole("main").locator('[id^="cfg-chunking."][id$="-hint"]').getByRole("alert").first()).toBeVisible();
  await expect(saveButton(page)).toBeDisabled();
  await expect(page.getByRole("tab", { name: /^Chunking/ }).getByLabel(/to fix/)).toBeVisible();
  await field(page, "chunking.max_characters").fill("4500");
  await expect(saveButton(page)).toBeEnabled();
});

test("editing chunk size, saving with a note, reload and API restart keep the new revision", async ({ page, request }) => {
  const profile = await makeProfile(request, "save");
  await open(page, profile);
  await showGroup(page, "Chunking");
  await field(page, "chunking.new_after_n_chars").fill("1000");
  await field(page, "chunking.max_characters").fill("2000");
  await page.getByLabel("Note").fill("smaller chunks");
  await saveButton(page).click();
  await expect(page.getByRole("heading", { name: `${profile.name} · revision 2` })).toBeVisible();

  const [latest, first] = await versionsOf(request, profile.id);
  expect(latest.revision).toBe(2);
  expect(latest.effective.chunking.max_characters).toBe(2000);
  expect(latest.note).toBe("smaller chunks");
  expect(first.effective.chunking.max_characters).toBe(4000);

  compose("restart", "api");
  await waitForApi(request);
  await page.reload();
  await expect(page.getByRole("heading", { name: `${profile.name} · revision 2` })).toBeVisible();
  await showGroup(page, "Chunking");
  await expect(field(page, "chunking.max_characters")).toHaveValue("2000");
});

test("compare shows the requires new index variant badge", async ({ page, request }) => {
  const profile = await makeProfile(request, "compare");
  await saveMax(request, profile, 3500, 1, "wider");
  await open(page, profile);
  await show(page, "History");
  const history = page.getByRole("region", { name: "Version history" });
  await history.getByRole("checkbox", { name: "Revision 1" }).check();
  await history.getByRole("checkbox", { name: "Revision 2" }).check();
  await show(page, "Compare");
  const comparison = page.getByRole("region", { name: "Comparison" });
  await expect(comparison.getByRole("heading", { name: /Revision 1 to 2/ })).toContainText("Requires new index variant");
  await expect(comparison.getByText("chunking.max_characters")).toBeVisible();
});

test("clone and reset append or create versions without changing history", async ({ page, request }) => {
  const profile = await makeProfile(request, "clone");
  await saveMax(request, profile, 3500, 1, "custom");
  await open(page, profile);

  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Reset" }).click();
  await expect(page.getByRole("heading", { name: `${profile.name} · revision 3` })).toBeVisible();
  const afterReset = await versionsOf(request, profile.id);
  expect(afterReset.map((v) => v.revision)).toEqual([3, 2, 1]);
  expect(afterReset[0].effective.chunking.max_characters).toBe(4000);
  expect(afterReset[1].effective.chunking.max_characters).toBe(3500);

  const cloneName = nameOf("copy");
  await page.getByRole("button", { name: "Clone", exact: true }).click();
  await page.getByRole("dialog").getByLabel("Name").fill(cloneName);
  await page.getByRole("dialog").getByRole("button", { name: "Clone", exact: true }).click();
  await expect(page.getByRole("heading", { name: new RegExp(`${cloneName} · revision 1`) })).toBeVisible();
  expect((await versionsOf(request, profile.id)).length).toBe(3);
});

test("an edit survives switching to another tab and back", async ({ page, request }) => {
  const profile = await makeProfile(request, "tabs");
  await open(page, profile);
  await showGroup(page, "Chunking");
  await field(page, "chunking.max_characters").fill("3000");
  await showGroup(page, "Embedding");
  await showGroup(page, "Chunking");
  await expect(field(page, "chunking.max_characters")).toHaveValue("3000");
});

test("a stale save shows the conflict message", async ({ page, request }) => {
  const profile = await makeProfile(request, "conflict");
  await open(page, profile);
  await saveMax(request, profile, 3500, 1, "someone else");
  await showGroup(page, "Chunking");
  await field(page, "chunking.max_characters").fill("3600");
  await saveButton(page).click();
  await expect(page.getByRole("alert").filter({ hasText: "This profile changed since you loaded it" })).toBeVisible();
  expect((await versionsOf(request, profile.id)).length).toBe(2);
});

test("a prompt version picked in the form is saved into the configuration", async ({ page, request }) => {
  const promptName = nameOf("answer");
  const created = await request.post("/api/v1/prompts", { data: { purpose: "answer", name: promptName } });
  expect(created.status()).toBe(201);
  const prompt = (await created.json()) as { latest_version: { id: string } };
  const profile = await makeProfile(request, "prompt");
  await open(page, profile);
  await showGroup(page, "Generation");
  const generation = page.getByRole("group", { name: "Generation", exact: true });
  await generation.getByLabel("Prompt", { exact: true }).selectOption({ label: promptName });
  await saveButton(page).click();
  await expect(page.getByRole("heading", { name: `${profile.name} · revision 2` })).toBeVisible();
  const [latest] = await versionsOf(request, profile.id);
  expect(latest.effective.generation.prompt_version_id).toBe(prompt.latest_version.id);
});

test("Settings shows masked credential status and unknown model availability", async ({ page, request }) => {
  const status = (await (await request.get("/api/v1/settings/status")).json()) as { credentials: { openai_api_key: { configured: boolean } } };
  await page.goto("/settings");
  const credentials = page.getByRole("main").getByRole("region", { name: "Credentials" });
  await expect(credentials.getByText(status.credentials.openai_api_key.configured ? "Configured" : "Not configured", { exact: true })).toBeVisible();
  await expect(page.getByRole("main").getByText("not probed", { exact: false })).toBeVisible();
});

test("layout at 1440, 1024 and 390 has no horizontal overflow", async ({ page, request }) => {
  const profile = await makeProfile(request, "layout");
  for (const width of [1440, 1024, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, profile);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(0);
  }
});
