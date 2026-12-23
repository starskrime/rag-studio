// Purpose: T19 sweep. Every route, populated / empty / error: no horizontal overflow, no serious or critical axe violation, no payload executed (hostile names seeded through the API); dialogs return focus; reduced motion stops animations.
// Needs `APP_ENV=test RAG_FAKE_AI=1 API_PORT=8100 WEB_PORT=3200` stack (fake models, no OpenAI call).
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { navItems } from "../../src/lib/nav";
import { createDataset, experimentBody, get, post, seedStack, type Detail } from "../stack/experiments";
import { noHorizontalOverflow } from "../stack/runs";

const IMG_NAME = "<img src=x onerror=window.__pwned=1>";
const SVG_NAME = '"><svg onload=window.__pwned=1>';

let routes: Record<string, string>; // populated route -> url
let emptyKb: string;
let dialogs = 0;

test.setTimeout(120_000);

test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  const seed = await seedStack(request, IMG_NAME);
  const kb = `?kb=${seed.kbId}`;
  emptyKb = (await post<{ id: string }>(request, "/knowledge-bases", { name: `e2e-sweep-empty-${seed.suffix}` }, 201)).id;
  const doc = (await get<{ items: { id: string; latest_run: { id: string } }[] }>(request, `/knowledge-bases/${seed.kbId}/documents`)).items[0];
  const chunk = (await get<{ items: { id: string }[] }>(request, `/pipeline-runs/${doc.latest_run.id}/chunks`)).items[0];
  const prompt = (await get<{ items: { id: string; purpose: string; default_version_id: string | null }[] }>(request, "/prompts?purpose=answer&limit=200")).items.find((p) => p.default_version_id)!;
  await post(request, `/prompts/${prompt.id}/clone`, { name: SVG_NAME + seed.suffix }, 201);
  const versionId = await createDataset(request, SVG_NAME + seed.suffix, ["What is attention?"]);
  const datasetId = (await get<{ items: { id: string; name: string }[] }>(request, "/evaluation-datasets?limit=200")).items.find((d) => d.name === SVG_NAME + seed.suffix)!.id;
  const experiment = await post<Detail>(request, "/experiments", experimentBody(seed, IMG_NAME + seed.suffix, versionId), 201);
  await request.dispose();
  routes = {
    ...Object.fromEntries(navItems.map((item) => [item.href, `${item.href}${kb}`])),
    "/documents/index-variants": `/documents/index-variants${kb}`,
    "/chunks/[id]": `/chunks/${chunk.id}`,
    "/runs/[id]": `/runs/${doc.latest_run.id}`,
    "/evaluations/[datasetId]": `/evaluations/${datasetId}`,
    "/experiments/new": `/experiments/new${kb}`,
    "/experiments/[experimentId]": `/experiments/${experiment.id}`,
    "/experiments/[experimentId]/results": `/experiments/${experiment.id}/results`,
  };
});

test.beforeEach(({ page }) => {
  dialogs = 0;
  page.on("dialog", (dialog) => {
    dialogs++;
    void dialog.dismiss();
  });
});

async function expectClean(page: Page) {
  await page.waitForLoadState("networkidle");
  await noHorizontalOverflow(page);
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const blocking = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(blocking.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  expect(dialogs).toBe(0);
}

const routeKeys = () => [...navItems.map((item) => item.href), "/documents/index-variants", "/chunks/[id]", "/runs/[id]", "/evaluations/[datasetId]", "/experiments/new", "/experiments/[experimentId]", "/experiments/[experimentId]/results"];

for (const route of new Set(routeKeys())) {
  test(`populated ${route}`, async ({ page }) => {
    await page.goto(routes[route]);
    await expectClean(page);
  });

  test(`empty ${route}`, async ({ page }) => {
    await page.goto(routes[route].replace(/kb=[^&]+/, `kb=${emptyKb}`));
    await expectClean(page);
  });

  test(`error ${route}`, async ({ page }) => {
    await page.route("**/api/v1/**", (r) => r.abort());
    await page.goto(routes[route]);
    await expectClean(page);
  });
}

for (const [path, trigger] of [
  ["/knowledge-bases", "Create"],
  ["/documents", "Upload"],
  ["/prompts", "New variant"],
  ["/embeddings", "Add model"],
  ["/embeddings", "Add connection"],
  ["/evaluations", "New dataset"],
  ["/evaluations", "Import dataset"],
] as const) {
  test(`${path} ${trigger} dialog returns focus on Escape`, async ({ page }) => {
    await page.goto(`${path}?kb=${emptyKb}`);
    const button = page.getByRole("main").getByRole("button", { name: trigger }).first();
    await button.click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(button).toBeFocused();
  });
}

test("reduced motion leaves no running animation on Overview", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(routes["/overview"]);
  await page.waitForLoadState("networkidle");
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});
