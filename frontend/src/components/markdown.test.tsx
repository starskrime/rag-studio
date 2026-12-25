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
    "$$\\htmlClass{x}{y}$$",
    "<svg onload=window.__pwned=1></svg>",
    "$$\\includegraphics{http://x/y.png}$$",
    "\\(\\href{javascript:alert(1)}{x}\\)",
    "\\(\\htmlClass{x}{y}\\)",
    "\\[\\includegraphics{http://x/y.png}\\]",
  ];
  test.each(corpus)("no active content from %s", (input) => {
    const out = html(input);
    expect(out).not.toMatch(/<script|<svg|onerror|href="javascript:|<img|href="data:|<a[ >]|class="x"/i);
  });
});

describe("Markdown rendering", () => {
  test("typesets the inline and block delimiters real answers use", () => {
    const out = html("It is\n\\[\ny\n=\n\\frac{a}{b}\\\\[2pt]\n\\]\nwith \\(d_{\\text{model}}\\) and \\(\\cos\\!\\left(x\\right)\\).");
    expect(out.match(/class="katex"/g)).toHaveLength(3);
    expect(out.match(/class="katex-display"/g)).toHaveLength(1);
    expect(out).not.toMatch(/katex-error|<h1/);
  });
  test("leaves code, escaped delimiters and dollar amounts as text", () => {
    const out = html("`\\(a\\)`\n\n```\n\\[\nb\n\\]\n```\n\n\\\\(c\\\\) costs $5 or $10");
    expect(out).not.toContain('class="katex');
    expect(out).toContain("<code>\\(a\\)</code>");
    expect(out).toContain("\\[\nb\n\\]");
    expect(out).toContain("\\(c\\) costs $5 or $10");
  });
  test("a citation beside a formula stays a button", () => {
    const out = html("\\(x\\)[S1] and\n\\[\ny\n\\]\n[S1]");
    expect(out.match(/<button/g)).toHaveLength(2);
    expect(out.match(/class="katex"/g)).toHaveLength(2);
  });
  test("renders $$ math", () => {
    expect(html("$$\\frac{a}{b}$$")).toContain('class="katex"');
  });
  test("renders a GFM table", () => {
    expect(html("| a | b |\n|---|---|\n| 1 | 2 |")).toContain("<table");
  });
  test("a streamed formula appears only once it is closed", () => {
    const answer = "Use \\(\\frac{a}{b}\\) and\n\\[\ny\n=\nx\n\\]\n`\\(code\\)` [S1]";
    for (let end = 1; end < answer.indexOf("`"); end++) {
      const page = document.createElement("div");
      page.innerHTML = html(answer.slice(0, end), true);
      expect(page.querySelector(".katex-error, h1")).toBeNull();
      page.querySelectorAll(".katex").forEach((formula) => formula.remove());
      expect("Use  and\n\n").toContain(page.textContent!.trimEnd());
    }
    expect(html(answer, true)).toBe(html(answer));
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
