// Purpose: UI-state tests using page.route; they prove how a saved answer with formulas is shown, not backend behavior.
import { expect, test } from "@playwright/test";

const fulfill = (body: unknown, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
const AT = "2026-12-25T00:00:00Z";

const ANSWER = String.raw`The scale is \(\sqrt{d_k}\) [S1].

\[
\mathrm{head}_i = \mathrm{Attention}(QW_i^Q, KW_i^K, VW_i^V) = \mathrm{softmax}\left(\frac{QW_i^Q (KW_i^K)^T}{\sqrt{d_k}}\right) VW_i^V, \quad i = 1, \ldots, h, \quad d_k = d_v = d_{model} / h
\]

Write it as ${"`"}\(x\)${"`"}. It costs $5 and $10.`;

const message = (id: string, patch: object) => ({
  id, conversation_id: "c1", status: "completed", reply_to_message_id: null, model: null, usage: null, latency_ms: null, cost: null, error: null, abstained: false,
  citation_warnings: [], retrieval_run_id: null, created_at: AT, completed_at: AT, generation: null, citations: [], ...patch,
});
const CITATION = {
  source_id: "S1", chunk_id: "h1", document_id: "d1", document_version_id: "v1", filename: "paper.pdf", section_path: [], pages: [4], primary_page: 4, element_refs: [],
  bbox_frac: [], marker_spans: [], reference_status: "valid", support_status: "unverified", evidence_available: true,
};

/** A saved answer shows its formulas typeset next to a working citation, leaves code and prices alone, and never widens the page. */
test("an answer with inline and block formulas is typeset", async ({ page }) => {
  const kb = { id: "k1", name: "Papers", description: "", document_count: 1, created_at: AT, updated_at: AT };
  const conversation = { id: "c1", title: "Attention", index_variant_id: "i1", updated_at: AT, message_count: 2, last_snippet: "" };
  const items = [
    message("m1", { role: "user", content: "How is attention scaled?" }),
    message("m2", { role: "assistant", content: ANSWER, reply_to_message_id: "m1", citations: [CITATION] }),
  ];
  await page.route("**/api/v1/**", (route) => route.fulfill(fulfill({ items: [], total: 0 })));
  await page.route("**/api/v1/knowledge-bases", (route) => route.fulfill(fulfill([kb])));
  await page.route("**/api/v1/knowledge-bases/k1", (route) => route.fulfill(fulfill(kb)));
  await page.route("**/api/v1/knowledge-bases/k1/conversations?*", (route) => route.fulfill(fulfill({ items: [conversation], total: 1, limit: 100, offset: 0 })));
  await page.route("**/api/v1/conversations/c1/messages?*", (route) => route.fulfill(fulfill({ conversation, items })));
  await page.goto("/chat?kb=k1&c=c1");

  const inline = page.locator("p", { hasText: "The scale is" });
  await expect(inline.locator(".katex")).toBeVisible();
  await expect(inline.getByRole("button", { name: "Source S1, paper.pdf page 4" })).toBeVisible();
  const block = page.locator("span.katex-display");
  await expect(block).toHaveCount(1);
  await expect(block).toBeVisible();
  await expect(page.locator(".katex")).toHaveCount(2);
  await expect(page.locator(".katex-error")).toHaveCount(0);

  const last = page.locator("p", { hasText: "It costs" });
  await expect(last).toHaveText(String.raw`Write it as \(x\). It costs $5 and $10.`);
  await expect(last.locator("code")).toHaveText(String.raw`\(x\)`);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});
