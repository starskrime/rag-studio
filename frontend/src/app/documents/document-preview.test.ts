// @vitest-environment jsdom
// Purpose: protects the preview contract per format: sandboxed iframe without scripts, literal capped text, DOCX placeholder.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import { DocumentPreview, TXT_CAP } from "@/app/documents/document-preview";
import type { Doc } from "@/lib/documents";

const doc = (format: Doc["format"]) =>
  ({ id: "d1", filename: `a.${format}`, format, checksum: "abc123", size_bytes: 2048 }) as Doc;

function render(d: Doc, text?: string) {
  const client = new QueryClient();
  if (text !== undefined) client.setQueryData(["document-text", d.id, d.checksum], text);
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(DocumentPreview, { doc: d })));
}

describe("DocumentPreview", () => {
  test("html renders in a sandboxed iframe without allow-scripts or same-origin", () => {
    const html = render(doc("html"), '<p>hi</p><script>alert(1)</script>');
    expect(html).toMatch(/<iframe[^>]* sandbox=""/);
    expect(html).not.toMatch(/allow-scripts|allow-same-origin/);
    expect(html).toContain("Content-Security-Policy");
    expect(html).not.toContain("alert(1)");
  });

  test("txt shows markup literally and caps long text behind show more", () => {
    expect(render(doc("txt"), "<b>x</b>")).toContain("&lt;b&gt;x&lt;/b&gt;");
    const long = render(doc("txt"), "a".repeat(TXT_CAP + 10));
    expect(long).toContain("Show more");
    expect(long).not.toContain("a".repeat(TXT_CAP + 1));
  });

  test("docx shows the ingestion placeholder with file name and size", () => {
    const html = render(doc("docx"));
    expect(html).toContain("Preview available after ingestion");
    expect(html).toContain("a.docx");
    expect(html).toContain("2.0 KB");
  });
});
