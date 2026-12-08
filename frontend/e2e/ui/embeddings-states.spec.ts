// Purpose: UI-state tests using page.route; they prove rendering and retry, not backend behavior.
import { expect, test, type Page } from "@playwright/test";

const fulfill = (body: unknown, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const failed = {
  id: "m1",
  repo_id: "acme/tiny-embed",
  revision: "a".repeat(40),
  catalog_id: "local:acme/tiny-embed",
  dimensions: 384,
  max_input_tokens: 512,
  license: "apache-2.0",
  size_bytes: 1000,
  progress_bytes: 0,
  status: "failed",
  error: { message: "Connection reset by the Hub.", correlation_id: "corr-123" },
  created_at: "2026-12-07T00:00:00Z",
  updated_at: "2026-12-07T00:00:00Z",
};

async function mockList(page: Page, rows: unknown[]) {
  await page.route("**/api/v1/embeddings/models", (route) =>
    route.request().method() === "GET" ? route.fulfill(fulfill(rows)) : route.fallback(),
  );
}

test("empty list offers suggested models that prefill the add dialog", async ({ page }) => {
  await mockList(page, []);
  await page.goto("/embeddings");
  await expect(page.getByRole("heading", { name: "No local models yet" })).toBeVisible();
  await page.getByRole("button", { name: "sentence-transformers/paraphrase-MiniLM-L3-v2" }).click();
  await expect(page.getByRole("dialog").getByLabel("Repository")).toHaveValue("sentence-transformers/paraphrase-MiniLM-L3-v2");
});

test("a gated repo without HF_TOKEN shows why Download is disabled", async ({ page }) => {
  await mockList(page, []);
  await page.route("**/api/v1/settings/status", (route) =>
    route.fulfill(fulfill({ credentials: { hf_token: { configured: false } } })),
  );
  await page.route("**/api/v1/embeddings/models", (route) =>
    route.request().method() === "POST"
      ? route.fulfill(fulfill({ ...failed, license_needs_accept: false, gated: true }))
      : route.fallback(),
  );
  await page.goto("/embeddings");
  await page.getByRole("button", { name: "Add model" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Repository").fill("acme/tiny-embed");
  await dialog.getByRole("button", { name: "Preview" }).click();
  await expect(dialog.getByText("HF_TOKEN")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Download" })).toBeDisabled();
});

test("a failed download shows its error with correlation id and Retry restarts it", async ({ page }) => {
  await mockList(page, [failed]);
  let retried: unknown = null;
  await page.route("**/api/v1/embeddings/models/download", async (route) => {
    retried = route.request().postDataJSON();
    await route.fulfill(fulfill({ ...failed, status: "queued", error: null }, 202));
  });
  await page.goto("/embeddings");
  const main = page.getByRole("main");
  await expect(main.getByText("Connection reset by the Hub.")).toBeVisible();
  await expect(main.getByText("corr-123")).toBeVisible();
  await main.getByRole("button", { name: "Retry" }).click();
  await expect.poll(() => retried).toEqual({ repo_id: "acme/tiny-embed", revision: failed.revision, accept_license: true });
});

test("Set as running model shows the start command and follows TEI until it runs", async ({ page }) => {
  const ready = {
    ...failed,
    status: "ready",
    error: null,
    progress_bytes: 1000,
    variants: [{ id: "v1", knowledge_base_id: "kb1", knowledge_base: "Papers", revision: 2 }],
  };
  await mockList(page, [ready]);
  let started = false;
  await page.route("**/api/v1/embeddings/runtime", (route) =>
    route.fulfill(
      fulfill(
        started
          ? { reachable: true, model_id: `/data/acme--tiny-embed/${ready.revision}`, catalog_id: ready.catalog_id }
          : { reachable: false, model_id: null, catalog_id: null },
      ),
    ),
  );
  await page.goto("/embeddings");
  const main = page.getByRole("main");
  await expect(main.getByText("Used by Papers r2")).toBeVisible();
  await main.getByRole("button", { name: "Set as running model" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(
    `LOCAL_EMBEDDINGS_MODEL=acme--tiny-embed/${ready.revision} docker compose --profile local-embeddings up -d embeddings`,
  )).toBeVisible();
  await expect(dialog.getByRole("status")).toHaveText("Waiting for the embeddings container…");
  started = true;
  await expect(dialog.getByRole("status")).toHaveText("Running");
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(dialog).toBeHidden();
});
