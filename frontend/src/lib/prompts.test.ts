// Purpose: protects the pure helpers Prompt Studio relies on: issue-to-field grouping and the line/word diff rows.
import { describe, expect, test } from "vitest";
import { diffRows, issuesByField, toUnifiedText, type Issue } from "@/lib/prompts";

const issue = (field: Issue["field"], code: string): Issue => ({ code, message: code, field, position: null });

describe("issuesByField", () => {
  test("issuesByField groups by field and keeps null-field issues under both", () => {
    const grouped = issuesByField([issue("system", "a"), issue("user", "b"), issue(null, "c")]);
    expect(grouped.system.map((i) => i.code)).toEqual(["a", "c"]);
    expect(grouped.user.map((i) => i.code)).toEqual(["b", "c"]);
  });
});

describe("diffRows", () => {
  test("diffRows marks added and removed lines", () => {
    expect(diffRows("one\ntwo", "one\nthree\nfour").map((r) => [r.kind, r.text])).toEqual([
      ["same", "one"],
      ["removed", "two"],
      ["added", "three"],
      ["added", "four"],
    ]);
  });

  test("diffRows pairs a changed line with word-level parts", () => {
    const [removed, added] = diffRows("the quick fox", "the slow fox");
    expect(removed.parts).toEqual([
      { text: "the ", changed: false },
      { text: "quick", changed: true },
      { text: " fox", changed: false },
    ]);
    expect(added.parts?.filter((p) => p.changed).map((p) => p.text)).toEqual(["slow"]);
  });

  test("diffRows of identical text is all same", () => {
    expect(diffRows("a\nb", "a\nb").every((r) => r.kind === "same")).toBe(true);
  });
});

describe("toUnifiedText", () => {
  test("toUnifiedText prefixes + and - and a space", () => {
    expect(toUnifiedText(diffRows("one\ntwo", "one\nthree"))).toBe(" one\n-two\n+three");
  });

  test("toUnifiedText of identical text has no markers", () => {
    expect(toUnifiedText(diffRows("a\nb", "a\nb"))).toBe(" a\n b");
  });
});
