// Purpose: knowledge base screen and selector against the real compose stack on WEB_PORT (default 3000); no mocks; serial; created KBs are removed through the API.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { compose } from "./compose";

test.describe.configure({ mode: "serial" });

type Kb = { id: string; name: string };

const runId = `e2e-${Date.now().toString(36)}`;
const nameOf = (label: string) => `${runId}-${label}`;
const notFoundId = "00000000-0000-4000-8000-000000000000";

let apiStopped = false;

const createKb = async (request: APIRequestContext, label: string) => {
  const response = await request.post("/api/v1/knowledge-bases", { data: { name: nameOf(label) } });
  expect(response.status()).toBe(201);
  return (await response.json()) as Kb;
};

const waitForApi = (request: APIRequestContext) =>
  expect
    .poll(async () => (await request.get("/api/v1/ready").catch(() => null))?.status(), { timeout: 90_000 })
    .toBe(200);

test.afterEach(async ({ request }) => {
  if (apiStopped) {
    compose("start", "api");
    apiStopped = false;
    await waitForApi(request);
  }
  const page = (await (await request.get(`/api/v1/knowledge-bases?q=${runId}&limit=200`)).json()) as { items: Kb[] };
  for (const kb of page.items) await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
});

// Below 1280 the labelled nav lives in the Sheet, so open it first.
async function primaryNav(page: Page) {
  const menu = page.getByRole("button", { name: "Open navigation" });
  if (await menu.isVisible()) await menu.click();
  return page.getByRole("navigation", { name: "Primary" });
}

const dialog = (page: Page) => page.getByRole("dialog");

test("empty state then create, duplicate shows the error under the name field and keeps the dialog open", async ({ page, request }) => {
  const total = ((await (await request.get("/api/v1/knowledge-bases?limit=1")).json()) as { total: number }).total;
  // Hold the real response so the skeleton is observable without racing it.
  await page.route("**/api/v1/knowledge-bases?*", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 500));
    await route.continue().catch(() => undefined);
  }, { times: 2 });
  await page.goto("/knowledge-bases");
  await expect(page.getByRole("main").locator('[aria-busy="true"]')).toBeVisible();

  const main = page.getByRole("main");
  if (total === 0) await expect(main.getByText("No knowledge bases yet")).toBeVisible();

  const name = nameOf("create");
  await main.getByRole("button", { name: "Create", exact: true }).first().click();
  await dialog(page).getByLabel("Name").fill(name);
  await dialog(page).getByRole("button", { name: "Create", exact: true }).click();
  await expect(dialog(page)).toHaveCount(0);
  await page.getByLabel("Search knowledge bases").fill(name);
  await expect(main.getByRole("cell", { name, exact: true })).toBeVisible();

  await main.getByRole("button", { name: "Create", exact: true }).first().click();
  await dialog(page).getByLabel("Name").fill(name.toUpperCase());
  await dialog(page).getByRole("button", { name: "Create", exact: true }).click();
  await expect(dialog(page).getByText("A knowledge base with this name already exists")).toBeVisible();
  await expect(dialog(page)).toBeVisible();
});

test("rename updates the table without reload", async ({ page, request }) => {
  const kb = await createKb(request, "before");
  await page.goto("/knowledge-bases");
  await page.getByLabel("Search knowledge bases").fill(kb.name);
  await page.evaluate(() => ((window as unknown as { loaded: boolean }).loaded = true));

  await page.getByRole("button", { name: `Rename ${kb.name}` }).click();
  const renamed = nameOf("after");
  await dialog(page).getByLabel("Name").fill(renamed);
  await dialog(page).getByRole("button", { name: "Save" }).click();
  await expect(dialog(page)).toHaveCount(0);

  await page.getByLabel("Search knowledge bases").fill(renamed);
  await expect(page.getByRole("main").getByRole("cell", { name: renamed, exact: true })).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { loaded?: boolean }).loaded)).toBe(true);
});

test("selecting writes ?kb=, survives reload, nav links keep kb", async ({ page, request }) => {
  const kb = await createKb(request, "select");
  const other = await createKb(request, "other");
  // Open on another KB: the page would otherwise default to the newest, leaving kb's Select disabled.
  await page.goto(`/knowledge-bases?kb=${other.id}`);
  await page.getByLabel("Search knowledge bases").fill(kb.name);
  await page.getByRole("button", { name: `Select ${kb.name}` }).click();
  await expect(page).toHaveURL(new RegExp(`kb=${kb.id}`));

  await page.reload();
  await expect(page).toHaveURL(new RegExp(`kb=${kb.id}`));
  // Below 768 the selector lives in the drawer with the nav; the open Sheet hides the page behind it.
  const nav = await primaryNav(page);
  await expect(page.getByRole("button", { name: "Knowledge base", exact: true })).toContainText(kb.name);
  await expect(nav.getByRole("link", { name: "Settings" })).toHaveAttribute("href", `/settings?kb=${kb.id}`);
  await expect(nav.getByRole("link", { name: "Knowledge Bases" })).toHaveAttribute("href", `/knowledge-bases?kb=${kb.id}`);
});

test("a stale kb id shows the not-found banner with a link and picks nothing", async ({ page }) => {
  await page.goto(`/knowledge-bases?kb=${notFoundId}`);
  const notice = page.getByRole("alert").filter({ hasText: "was not found" });
  await expect(notice).toBeVisible();
  await expect(notice.getByRole("link", { name: "Manage knowledge bases" })).toBeVisible();
  await primaryNav(page);
  await expect(page.getByRole("button", { name: "Knowledge base", exact: true })).toContainText("Knowledge base not found");
  await expect(page.locator('[aria-current="true"]')).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("kb")).toBe(notFoundId);
});

test("deleting the selected KB drops it from kb (the first remaining KB is reselected); deleting another KB keeps the selection", async ({ page, request }) => {
  const selected = await createKb(request, "keep");
  const other = await createKb(request, "other");
  await page.goto(`/knowledge-bases?kb=${selected.id}`);
  await page.getByLabel("Search knowledge bases").fill(runId);

  await page.getByRole("button", { name: `Delete ${other.name}` }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("cell", { name: other.name, exact: true })).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("kb")).toBe(selected.id);

  await page.getByRole("button", { name: `Delete ${selected.name}` }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("cell", { name: selected.name, exact: true })).toHaveCount(0);
  await expect.poll(() => new URL(page.url()).searchParams.get("kb")).not.toBe(selected.id);
});

test("stopping api shows ErrorState with a correlation id and Retry recovers", async ({ page, request }) => {
  compose("stop", "api");
  apiStopped = true;
  await page.goto("/knowledge-bases");
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("Correlation ID");

  compose("start", "api");
  apiStopped = false;
  await waitForApi(request);
  await expect(async () => {
    await alert.getByRole("button", { name: "Retry" }).click();
    await expect(alert).toHaveCount(0, { timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  await expect(page.getByLabel("Search knowledge bases")).toBeVisible();
});

test("no horizontal page overflow at the project's width", async ({ page, request }) => {
  await createKb(request, "overflow");
  await page.goto("/knowledge-bases");
  await page.getByLabel("Search knowledge bases").fill(runId);
  await expect(page.getByRole("main").getByRole("cell", { name: nameOf("overflow"), exact: true })).toBeVisible();
  const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  expect(fits).toBe(true);
});

test("clicking a KB name opens its documents", async ({ page, request }) => {
  const kb = await createKb(request, "open");
  await page.goto("/knowledge-bases");
  await page.getByLabel("Search knowledge bases").fill(kb.name);
  await page.getByRole("link", { name: kb.name }).click();
  await expect(page).toHaveURL(new RegExp(`/documents\\?kb=${kb.id}`));
  await expect(page.getByRole("heading", { name: "Documents", level: 1 })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(kb.name);
});

test("the KB selector sits in the sidebar, below the brand and directly above Overview", async ({ page, request }) => {
  await createKb(request, "pos");
  await page.goto("/knowledge-bases");
  // The sidebar (aside, or the drawer below 768) is the Primary nav's parent.
  const sidebar = (await primaryNav(page)).locator("..");
  const selector = sidebar.getByRole("button", { name: "Knowledge base", exact: true });
  await expect(selector).toBeVisible();
  const box = (await selector.boundingBox())!;
  const overview = (await sidebar.getByRole("link", { name: "Overview" }).boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(overview.y);
  await expect(page.locator("header").getByRole("button", { name: "Knowledge base", exact: true })).toHaveCount(0);
});
