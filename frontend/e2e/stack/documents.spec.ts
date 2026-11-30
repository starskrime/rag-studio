// Purpose: the Documents screen against the real compose stack on WEB_PORT (default 3000) (desktop and mobile); no mocks; fixtures are generated here; each test's KB is removed through the API.
import { writeFileSync } from "node:fs";
import { crc32 } from "node:zlib";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

type Kb = { id: string; document_count: number };
type Created = { document: { id: string } };

const pdf = (pages: number) =>
  Buffer.from(
    `%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[${Array.from({ length: pages }, (_, i) => `${i + 3} 0 R`).join(" ")}]/Count ${pages}>>endobj\n` +
      Array.from({ length: pages }, (_, i) => `${i + 3} 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n`).join("") +
      `trailer<</Root 1 0 R/Size ${pages + 3}>>\n%%EOF`,
  );

/** A stored (uncompressed) zip holding the two members the server requires of a DOCX. */
function docx(): Buffer {
  const parts: Buffer[] = [];
  const central: Buffer[] = [];
  let offset = 0;
  for (const [name, text] of [["[Content_Types].xml", "<Types/>"], ["word/document.xml", "<w:document/>"]]) {
    const nameBytes = Buffer.from(name);
    const data = Buffer.from(text);
    const common = Buffer.alloc(26);
    common.writeUInt16LE(20, 0); // version needed
    common.writeUInt32LE(crc32(data), 10);
    common.writeUInt32LE(data.length, 14); // compressed size
    common.writeUInt32LE(data.length, 18); // uncompressed size
    common.writeUInt16LE(nameBytes.length, 22);
    const local = Buffer.concat([Buffer.from("PK\x03\x04"), common, nameBytes, data]);
    const entry = Buffer.alloc(42);
    common.copy(entry, 2, 0, 26);
    entry.writeUInt32LE(offset, 38);
    central.push(Buffer.concat([Buffer.from("PK\x01\x02"), entry, nameBytes]));
    parts.push(local);
    offset += local.length;
  }
  const directory = Buffer.concat(central);
  const end = Buffer.alloc(22);
  end.write("PK\x05\x06", 0, "latin1");
  end.writeUInt16LE(2, 8);
  end.writeUInt16LE(2, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...parts, directory, end]);
}

const html =
  '<html><body><h1>Hello preview</h1><img src="https://example.invalid/x.png" alt="remote"><script>top.document.title="pwned"</script><a href="javascript:alert(1)">link</a></body></html>';
const pdfType = "application/pdf";

let kb: Kb;

test.beforeEach(async ({ request }) => {
  const response = await request.post("/api/v1/knowledge-bases", { data: { name: `e2e-docs-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}` } });
  kb = (await response.json()) as Kb;
});

test.afterEach(async ({ request }) => {
  await request.delete(`/api/v1/knowledge-bases/${kb.id}`);
});

/** Upload through the API and open the document's detail pane. */
async function open(page: Page, request: APIRequestContext, name: string, mimeType: string, buffer: Buffer) {
  const response = await request.post(`/api/v1/knowledge-bases/${kb.id}/documents`, { multipart: { file: { name, mimeType, buffer } } });
  expect(response.status()).toBe(201);
  const { document } = (await response.json()) as Created;
  await page.goto(`/documents?kb=${kb.id}&doc=${document.id}`);
}

const documentCount = async (request: APIRequestContext) => ((await (await request.get(`/api/v1/knowledge-bases/${kb.id}`)).json()) as Kb).document_count;

// Purpose: the file-select block rejects bad files, a real upload shows a progress bar, then the row and detail appear.
test("uploads a PDF with progress and shows the row", async ({ page }) => {
  await page.goto(`/documents?kb=${kb.id}`);
  await expect(page.getByText("No documents yet")).toBeVisible();
  await page.getByRole("button", { name: "Upload" }).first().click();
  const dialog = page.getByRole("dialog");
  const upload = dialog.getByRole("button", { name: "Upload", exact: true });
  await expect(upload).toBeDisabled();

  await dialog.getByLabel("Choose file").setInputFiles({ name: "notes.png", mimeType: "image/png", buffer: Buffer.from("x") });
  await expect(dialog.getByRole("alert")).toContainText("Unsupported file type");
  await expect(upload).toBeDisabled();

  await dialog.getByLabel("Choose file").setInputFiles({ name: "paper.pdf", mimeType: pdfType, buffer: pdf(1) });
  await expect(dialog.getByText("paper.pdf")).toBeVisible();
  await expect(upload).toBeEnabled();

  // Hold the real request so the in-flight bar is observable without racing it.
  await page.route("**/documents", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.continue();
  });
  await upload.click();
  await expect(dialog.getByRole("progressbar", { name: "Upload progress" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "paper.pdf" })).toBeVisible();
  await expect(page.getByRole("row", { name: /paper\.pdf.*PDF.*1/ })).toBeVisible();
});

// Purpose: a 12 MB upload passes the Next proxy, whose buffered-body default of 10 MB would otherwise hang it (proxyClientMaxBodySize).
test("uploads a file larger than the proxy default", async ({ page }) => {
  await page.goto(`/documents?kb=${kb.id}`);
  await page.getByRole("button", { name: "Upload" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Choose file").setInputFiles({ name: "big.pdf", mimeType: pdfType, buffer: Buffer.concat([pdf(1), Buffer.alloc(12 * 1024 * 1024)]) });
  await dialog.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByRole("heading", { name: "big.pdf" })).toBeVisible();
});

// Purpose: a 70 MB upload (past both the API cap and the proxy's 64 MB buffer) ends in the server's own 413 message, not a hang.
test("an oversize upload shows the server's size limit", async ({ page }, testInfo) => {
  const huge = testInfo.outputPath("huge.pdf"); // Playwright refuses in-memory buffers over 50 MB
  writeFileSync(huge, Buffer.concat([pdf(1), Buffer.alloc(70 * 1024 * 1024)]));
  await page.goto(`/documents?kb=${kb.id}`);
  await page.getByRole("button", { name: "Upload" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Choose file").setInputFiles(huge);
  await dialog.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("exceeds the 50 MB limit");
});

// Purpose: uploading identical bytes offers "Create new version", which adds Version 2 to the same document.
test("duplicate offers Create new version", async ({ page, request }) => {
  await open(page, request, "paper.pdf", pdfType, pdf(1));
  await page.getByRole("button", { name: "Upload" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Choose file").setInputFiles({ name: "again.pdf", mimeType: pdfType, buffer: pdf(1) });
  await dialog.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(dialog.getByRole("alert")).toContainText("already exists");
  await dialog.getByRole("button", { name: "Create new version" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Version 2" })).toBeVisible();
});

// Purpose: the PDF preview draws a canvas and Next/Previous move the page number.
test("PDF preview renders a canvas and page controls move", async ({ page, request }) => {
  await open(page, request, "two.pdf", pdfType, pdf(2));
  const viewer = page.getByRole("group", { name: "PDF preview" });
  await expect(viewer.locator("canvas")).toBeVisible();
  await expect(viewer.getByLabel("Page")).toHaveValue("1");
  await expect(viewer.getByRole("button", { name: "Previous" })).toBeDisabled();
  await viewer.getByRole("button", { name: "Next" }).click();
  await expect(viewer.getByLabel("Page")).toHaveValue("2");
  await expect(viewer.getByRole("button", { name: "Next" })).toBeDisabled();
  await viewer.getByRole("button", { name: "Previous" }).click();
  await expect(viewer.getByLabel("Page")).toHaveValue("1");
});

// Purpose: a hostile HTML upload is sanitized and sandboxed: no script runs (the page title sentinel stays) and no remote request is made.
test("HTML preview runs no script and loads nothing remote", async ({ page, request }) => {
  const remote: string[] = [];
  page.on("request", (req) => {
    if (req.url().includes("example.invalid")) remote.push(req.url());
  });
  await open(page, request, "page.html", "text/html", Buffer.from(html));
  await expect(page.locator("iframe")).toHaveAttribute("sandbox", "");
  const body = page.frameLocator("iframe").locator("body");
  await expect(body).toContainText("Hello preview");
  await expect(body.locator("img[src], script, a[href]")).toHaveCount(0);
  await page.waitForTimeout(500);
  await expect(page).not.toHaveTitle("pwned");
  expect(remote).toEqual([]);
});

// Purpose: TXT shows its markup literally; DOCX shows the placeholder until T08 extracts text.
test("TXT and DOCX previews", async ({ page, request }) => {
  await open(page, request, "n.txt", "text/plain", Buffer.from("<b>bold</b> text"));
  await expect(page.locator("pre")).toHaveText("<b>bold</b> text");
  await open(page, request, "report.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", docx());
  await expect(page.getByText("Preview available after ingestion")).toBeVisible();
});

// Purpose: delete asks for confirmation naming the file, then the list empties and the KB's document count drops to 0.
test("delete confirms and the KB document count drops", async ({ page, request }) => {
  await open(page, request, "paper.pdf", pdfType, pdf(1));
  expect(await documentCount(request)).toBe(1);
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("alertdialog")).toContainText("paper.pdf");
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No documents yet")).toBeVisible();
  expect(await documentCount(request)).toBe(0);
});

// Purpose: neither the empty screen nor a selected document with its preview scrolls the page sideways.
test("no horizontal overflow on /documents", async ({ page, request }) => {
  const overflows = () => page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  await page.goto(`/documents?kb=${kb.id}`);
  await expect(page.getByText("No documents yet")).toBeVisible();
  expect(await overflows()).toBe(false);
  await open(page, request, "a-rather-long-file-name-for-the-overflow-check.pdf", pdfType, pdf(1));
  await expect(page.locator("canvas")).toBeVisible();
  expect(await overflows()).toBe(false);
});

// Purpose: the sample button downloads and verifies the real paper, so it needs the network (E2E_NETWORK=1).
test("Load sample paper", async ({ page }) => {
  test.skip(!process.env.E2E_NETWORK, "needs the network: set E2E_NETWORK=1");
  test.setTimeout(120_000);
  await page.goto(`/documents?kb=${kb.id}`);
  await page.getByRole("button", { name: "Load sample paper" }).first().click();
  await expect(page.getByText("Attention Is All You Need")).toBeVisible({ timeout: 90_000 });
  await expect(page.locator("canvas")).toBeVisible();
});
