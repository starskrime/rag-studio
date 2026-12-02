// @vitest-environment jsdom
// Purpose: protects the answer renderer: untrusted model output cannot inject script, handlers, images or unsafe links, and valid math, tables and citation chips render.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import { Markdown } from "@/components/markdown";

const sources = { S1: { label: "Source S1, a.pdf page 3" } };
const html = (text: string, streaming = false) =>
  renderToStaticMarkup(<Markdown text={text} streaming={streaming} sources={sources} activeSource={null} onOpen={() => {}} />);

describe("Markdown XSS corpus", () => {
  const corpus = [
    '<img src=x onerror="alert(1)">',
    "[x](javascript:alert(1))",
    "[x](data:text/html;base64,PHNjcmlwdD4=)",
    "![](https://evil.example/?q=secret)",
    "<script>alert(1)</script>",
    "$$\\href{javascript:alert(1)}{x}$$",
    "$\\href{javascript:alert(1)}{x}$",
    "$\\htmlClass{x}{y}$",
    "<svg onload=window.__pwned=1></svg>",
    "$\\includegraphics{http://x/y.png}$",
  ];
  test.each(corpus)("no active content from %s", (input) => {
    const out = html(input);
    expect(out).not.toMatch(/<script|<svg|onerror|href="javascript:|<img|href="data:|<a[ >]|class="x"/i);
  });
});

describe("Markdown rendering", () => {
  test("renders inline and display math", () => {
    expect(html("$x^2$")).toContain('class="katex"');
    expect(html("$$\\frac{a}{b}$$")).toContain('class="katex"');
  });
  test("renders a GFM table", () => {
    expect(html("| a | b |\n|---|---|\n| 1 | 2 |")).toContain("<table");
  });
  test("an unterminated $$ is plain text while streaming and a closed one renders", () => {
    expect(html("$$x^2", true)).not.toContain('class="katex');
    expect(html("$$x^2$$", true)).toContain('class="katex');
  });
  test("a recursive macro terminates", { timeout: 2000 }, () => {
    expect(() => html("$$\\def\\a{\\a\\a}\\a$$")).not.toThrow();
  });
  test("a known source is a button and an unknown one is inert text labelled invalid", () => {
    expect(html("claim [S1]")).toContain("<button");
    const bad = html("claim [S9]");
    expect(bad).toContain("invalid");
    expect(bad).not.toContain("<button");
  });
});
