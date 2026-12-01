// Purpose: protects the citation marker rule shared with the backend and the remark plugin that turns markers into chip links.
import { describe, expect, test } from "vitest";
import type { Root } from "mdast";
import { CITATION_RE, remarkCitations } from "@/lib/citations";

const ids = (text: string) => [...text.matchAll(CITATION_RE)].map((m) => m[1]);

describe("CITATION_RE", () => {
  test("matches single, comma and adjacent markers", () => {
    expect(ids("a [S1] b")).toEqual(["S1"]);
    expect(ids("[S1, S2]")).toEqual(["S1, S2"]);
    expect(ids("[S1][S2]")).toEqual(["S1", "S2"]);
  });
  test("ignores malformed markers", () => {
    for (const text of ["[S]", "[s1]", "[S1", "[S1; S2]", ""]) expect(ids(text)).toEqual([]);
  });
});

const run = (tree: Root) => {
  remarkCitations()(tree);
  return tree;
};

describe("remarkCitations", () => {
  test("replaces markers by one link per id", () => {
    const tree = run({ type: "root", children: [{ type: "paragraph", children: [{ type: "text", value: "see [S1][S2, S3] ok" }] }] });
    const kids = (tree.children[0] as { children: { type: string; url?: string; value?: string }[] }).children;
    expect(kids.filter((k) => k.type === "link").map((k) => k.url)).toEqual(["#cite-S1", "#cite-S2", "#cite-S3"]);
    expect(kids[0].value).toBe("see ");
    expect(kids.at(-1)?.value).toBe(" ok");
  });
  test("leaves code and inline code alone", () => {
    const tree = run({
      type: "root",
      children: [
        { type: "code", value: "[S1]" },
        { type: "paragraph", children: [{ type: "inlineCode", value: "[S1]" }] },
      ],
    });
    expect(JSON.stringify(tree)).not.toContain("cite-");
  });
});
