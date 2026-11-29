// Purpose: protects the one place that builds nav hrefs so the selected KB survives navigation.
import { describe, expect, test } from "vitest";
import { hrefWithKb, navItems } from "@/lib/nav";

describe("hrefWithKb", () => {
  test("hrefWithKb keeps kb and existing params", () => {
    expect(hrefWithKb("/documents?tab=a", "kb-1")).toBe("/documents?tab=a&kb=kb-1");
  });

  test("returns the href untouched without a kb", () => {
    expect(hrefWithKb("/documents", null)).toBe("/documents");
  });
});

describe("navItems", () => {
  test("Documents is enabled once T04 delivers it", () => {
    expect(navItems.find((item) => item.label === "Documents")?.enabled).toBe(true);
  });
});
