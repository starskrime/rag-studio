// Purpose: document previews against the real compose stack on :3000; PDF canvas renders, HTML runs no script and loads no remote image, TXT is literal, 
import { expect, test } from "@playwright/test";

type Created = { document: { id: string } };

const pdfBytes = Buffer.from(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n" +
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R/Size 4>>\n%%EOF",
);
const html =
  '<html><body><h1>Hello preview</h1><img src="https://example.invalid/x.png" alt="remote"><script>document.title="pwned"</script><a href="javascript:alert(1)">link</a></body></html>';

let kb = "";

test.beforeEach(async ({ request }) => {
  const response = await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-prev-${Date.now().toString(36)}` } });
  kb = ((await response.json()) as { id: string }).id;
});

test.afterEach(async ({ request }) => {
  await request.delete(`/api/v1/knowledge-bases/${kb}`);
});

async function open(page: import("@playwright/test").Page, request: import("@playwright/test").APIRequestContext, name: string, mimeType: string, buffer: Buffer) {
  const response = await request.post(`/api/v1/knowledge-bases/${kb}/documents`, { multipart: { file: { name, mimeType, buffer } } });
  expect(response.ok()).toBeTruthy();
  const { document } = (await response.json()) as Created;
  await page.goto(`/documents?kb=${kb}&doc=${document.id}`);
}

test("pdf renders a canvas with page navigation", async ({ page, request }) => {
  await open(page, request, "one.pdf", "application/pdf", pdfBytes);
  await expect(page.locator("canvas")).toBeVisible();
  await expect(page.getByLabel("Page")).toHaveValue("1");
  await expect(page.getByRole("group", { name: "PDF preview" }).getByRole("button", { name: "Next" })).toBeDisabled();
});

test("html is sanitized and sandboxed", async ({ page, request }) => {
  await open(page, request, "page.html", "text/html", Buffer.from(html));
  const frame = page.locator("iframe");
  await expect(frame).toHaveAttribute("sandbox", "");
  const body = page.frameLocator("iframe").locator("body");
  await expect(body).toContainText("Hello preview");
  await expect(body.locator("img[src], script")).toHaveCount(0);
  await expect(body.locator("a[href]")).toHaveCount(0);
  await expect(page).not.toHaveTitle("pwned");
});

test("txt shows markup literally", async ({ page, request }) => {
  await open(page, request, "n.txt", "text/plain", Buffer.from("<b>bold</b> text"));
  await expect(page.locator("pre")).toHaveText("<b>bold</b> text");
});
