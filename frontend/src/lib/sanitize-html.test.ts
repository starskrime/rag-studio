// @vitest-environment jsdom
// Purpose: protects the HTML preview boundary: untrusted markup is stripped of script, handlers and remote loads, and the CSP rides inside srcdoc.
import { describe, expect, test } from "vitest";
import { previewSrcDoc, sanitizeHtml } from "@/lib/sanitize-html";

describe("sanitizeHtml", () => {
  test("strips script elements and inline event handlers", () => {
    const clean = sanitizeHtml('<p onclick="x()">hi</p><script>alert(1)</script><img src="data:image/png;base64,AAAA" onerror="x()">');
    expect(clean).toContain("<p>hi</p>");
    expect(clean).not.toMatch(/script|onclick|onerror/i);
  });

  test("drops remote images and javascript: links but keeps the text", () => {
    const clean = sanitizeHtml('<img src="https://evil.test/p.png"><a href="javascript:alert(1)">click</a><link rel="stylesheet" href="https://evil.test/a.css">');
    expect(clean).not.toMatch(/evil\.test|javascript:|<link/i);
    expect(clean).toContain("click");
  });
});

describe("previewSrcDoc", () => {
  test("wraps the sanitized body with a deny-all CSP meta", () => {
    const doc = previewSrcDoc("<p>x</p>");
    expect(doc).toContain(`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">`);
    expect(doc).toContain("<p>x</p>");
  });
});
