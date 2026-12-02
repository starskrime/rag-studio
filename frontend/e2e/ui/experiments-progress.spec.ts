// Purpose: the experiment page from mocked API responses and a fake EventSource: real counts and bar label, reconnecting state, Cancel confirmation, Retry failed only with failures, results filters and detail.
import { expect, test, type Page, type Route } from "@playwright/test";

const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
const noOverflow = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

const counts = (c: Partial<Record<string, number>>) => ({ pending: 0, running: 0, succeeded: 0, failed: 0, cancelled: 0, ...c });
const detail = (status: string, c: Record<string, number>, extra: Record<string, unknown> = {}) => ({
  id: "e1", name: "Prompt sweep", status, dataset_version_id: "dv1", manifest: { name: "Prompt sweep", variants: [{ label: "v1" }] }, manifest_hash: "mh", source_manifest_hash: "sh",
  repetitions: 1, case_concurrency: 2, include_followups: true, cancel_requested: false, created_at: "2026-12-01T10:00:00Z", started_at: null, finished_at: null, error: null,
  variants: [{ id: "va", label: "v1", position: 0, factors: {}, counts: counts({ succeeded: 3, failed: 1, pending: 1 }) }, { id: "vb", label: "v2", position: 1, factors: {}, counts: counts({ succeeded: 5 }) }],
  planned: 10, counts: counts(c),
  evaluation_runs: [{ id: "r1", experiment_variant_id: "va", repetition: 1, status: "running", counts: counts({ succeeded: 3 }) }],
  failed_results: c.failed ? [{ experiment_variant_id: "va", repetition: 1, case_id: "q4", error_code: "model_error", error_message: "boom", attempt: 2 }] : [],
  cost_so_far: null, budget: { max_llm_calls: 100, llm_calls: 12, cost_ceiling_usd: null }, ...extra,
});

const row = (id: string, variant: string, status: string, extra: Record<string, unknown> = {}) => ({
  id, experiment_variant_id: variant, repetition: 1, case_id: id, status, attempt: 1, attempts: [{ attempt: 1, status, error_code: null }], question_sent: `Question ${id}`,
  history_sent: [{ role: "user", content: "earlier" }], rewritten_query: null, answer: `Answer ${id}`, candidates: [{ chunk_id: "c1" }], selected_sources: [], citations: { valid: ["S1"], invalid: [] },
  trace_ref: null, usage: null, total_ms: 1200, cost_usd: null, error_code: null, error_message: null, ...extra,
});

/** Replaces EventSource with a handle the test drives: `__emit(type, payload)` and `__drop()`. */
async function fakeStream(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    class FakeEventSource {
      static CONNECTING = 0;
      static OPEN = 1;
      static CLOSED = 2;
      readyState = 0;
      onopen: (() => void) | null = null;
      onerror: (() => void) | null = null;
      listeners: Record<string, ((e: { data: string }) => void)[]> = {};
      constructor() {
        w.__es = this;
        setTimeout(() => { this.readyState = 1; this.onopen?.(); }, 0);
      }
      addEventListener(type: string, fn: (e: { data: string }) => void) { (this.listeners[type] ??= []).push(fn); }
      close() { this.readyState = 2; }
    }
    w.EventSource = FakeEventSource;
    w.__emit = (type: string, payload: unknown) => (w.__es as FakeEventSource).listeners[type]?.forEach((fn) => fn({ data: JSON.stringify({ sequence: 1, type, payload, created_at: "" }) }));
    w.__drop = () => { const es = w.__es as FakeEventSource; es.readyState = 2; es.onerror?.(); };
  });
}

test("progress shows API counts, the bar label with real counts and live progress events", async ({ page }) => {
  await fakeStream(page);
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("running", { succeeded: 8, failed: 1, running: 1 })));
  await page.goto("/experiments/e1");
  await expect(page.getByText("8 of 10 succeeded")).toBeVisible();
  await expect(page.getByText("Succeeded", { exact: true }).first().locator("..")).toContainText("8");
  await expect(page.getByText("Cost", { exact: true }).locator("..")).toContainText("unavailable");
  await expect(page.getByText("Reconnecting")).toHaveCount(0);
  await page.evaluate(() => (window as unknown as { __emit: (t: string, p: unknown) => void }).__emit("progress", { pending: 0, running: 0, succeeded: 9, failed: 1, cancelled: 0, cost_usd: "0.5", llm_calls: 20 }));
  await expect(page.getByText("9 of 10 succeeded")).toBeVisible();
  await expect(page.getByText("$0.5000")).toBeVisible();
  await noOverflow(page);
});

test("a dropped stream shows the Reconnecting badge", async ({ page }) => {
  await fakeStream(page);
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("running", { succeeded: 8, running: 2 })));
  await page.goto("/experiments/e1");
  await expect(page.getByText("8 of 10 succeeded")).toBeVisible();
  await page.evaluate(() => (window as unknown as { __drop: () => void }).__drop());
  await expect(page.getByRole("status").filter({ hasText: "Reconnecting" })).toBeVisible();
});

test("Cancel asks for confirmation before sending", async ({ page }) => {
  await fakeStream(page);
  let cancelled = 0;
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("running", { succeeded: 8, running: 2 })));
  await page.route("**/api/v1/experiments/e1/cancel", (route) => { cancelled += 1; return ok(route, detail("cancelled", { succeeded: 8, cancelled: 2 }), 202); });
  await page.goto("/experiments/e1");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  expect(cancelled).toBe(0);
  await page.getByRole("button", { name: "Cancel experiment" }).click();
  await expect(page.getByText("Cancelled", { exact: true }).first()).toBeVisible();
  expect(cancelled).toBe(1);
});

test("Retry failed shows only when failed rows exist and sends retry_failed", async ({ page }) => {
  await fakeStream(page);
  let current = detail("completed_with_failures", { succeeded: 9, failed: 1 });
  let retried = "";
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, current));
  await page.route("**/api/v1/experiments/e1/run?*", (route) => { retried = route.request().url(); current = detail("queued", { succeeded: 9, pending: 1 }); return ok(route, current, 202); });
  await page.goto("/experiments/e1");
  await expect(page.getByText("model_error")).toBeVisible();
  await page.getByRole("button", { name: "Retry failed" }).click();
  await expect.poll(() => retried).toContain("retry_failed=true");
  await expect(page.getByRole("button", { name: "Retry failed" })).toHaveCount(0);
});

test("a double click on Run sends one request", async ({ page }) => {
  await fakeStream(page);
  let current = detail("draft", {});
  let posts = 0;
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, current));
  await page.route("**/api/v1/experiments/e1/run*", async (route) => { posts += 1; await new Promise((r) => setTimeout(r, 300)); current = detail("queued", { pending: 10 }); return ok(route, current, 202); });
  await page.goto("/experiments/e1");
  await page.getByRole("button", { name: "Run", exact: true }).dblclick();
  await expect(page.getByRole("button", { name: "Run", exact: true })).toHaveCount(0);
  expect(posts).toBe(1);
});

test("Resume unfinished shows for a cancelled experiment but not for budget_stopped", async ({ page }) => {
  await fakeStream(page);
  let current = detail("cancelled", { succeeded: 4, cancelled: 6 });
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, current));
  await page.goto("/experiments/e1");
  await expect(page.getByRole("button", { name: "Resume unfinished" })).toBeVisible();
  current = detail("budget_stopped", { succeeded: 4, pending: 6 });
  await page.reload();
  await expect(page.getByText("Budget stopped").first()).toBeVisible();
  await expect(page.getByRole("button", { name: /Retry failed|Resume unfinished/ })).toHaveCount(0);
});

test("a completed experiment without failures has no Retry failed", async ({ page }) => {
  await fakeStream(page);
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("completed", { succeeded: 10 })));
  await page.goto("/experiments/e1");
  await expect(page.getByText("10 of 10 succeeded")).toBeVisible();
  await expect(page.getByRole("button", { name: /Retry failed|Resume unfinished/ })).toHaveCount(0);
});

test("results filter by variant and status and the detail shows history, citations and attempts", async ({ page }) => {
  await fakeStream(page);
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("completed_with_failures", { succeeded: 9, failed: 1 })));
  const asked: string[] = [];
  await page.route("**/api/v1/experiments/e1/results?*", (route) => {
    asked.push(route.request().url());
    const url = new URL(route.request().url());
    const items = [row("q1", "va", "succeeded"), row("q4", "va", "failed", { error_code: "model_error", error_message: "boom", answer: null })].filter((r) => !url.searchParams.get("status") || r.status === url.searchParams.get("status"));
    return ok(route, { items, total: items.length, limit: 50, offset: 0 });
  });
  await page.goto("/experiments/e1");
  await page.getByRole("tab", { name: "Results" }).click();
  await expect(page.getByRole("row")).toHaveCount(3);
  await page.getByLabel("Filter by status").selectOption("failed");
  await expect(page.getByRole("row")).toHaveCount(2);
  await page.getByLabel("Filter by variant").selectOption("va");
  await expect.poll(() => asked.at(-1)).toContain("variant_id=va");
  await page.getByLabel("Filter by status").selectOption("");
  await page.getByRole("button", { name: "v1" }).first().click();
  const detailPane = page.getByRole("main");
  await expect(detailPane.getByText("Answer q1")).toBeVisible();
  for (const title of ["History sent", "Citations", "Candidates", "Attempts"]) await expect(detailPane.getByRole("heading", { name: title })).toBeVisible();
  await noOverflow(page);
});

test("the manifest tab shows the stored manifest", async ({ page }) => {
  await fakeStream(page);
  await page.route("**/api/v1/experiments/e1", (route) => ok(route, detail("completed", { succeeded: 10 })));
  await page.goto("/experiments/e1");
  await page.getByRole("tab", { name: "Manifest" }).click();
  await expect(page.getByText("mh", { exact: true })).toBeVisible();
  await noOverflow(page);
});
