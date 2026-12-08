// Purpose: protects the one place that builds nav hrefs so the selected KB survives navigation.
import { describe, expect, test } from "vitest";
import { homeItem, hrefWithKb, navItems } from "@/lib/nav";

describe("hrefWithKb", () => {
  test("hrefWithKb keeps kb and existing params", () => {
    expect(hrefWithKb("/documents?tab=a", "kb-1")).toBe("/documents?tab=a&kb=kb-1");
  });

  test("returns the href untouched without a kb", () => {
    expect(hrefWithKb("/documents", null)).toBe("/documents");
  });
});

describe("navItems", () => {
  test("Vector Explorer is enabled at /vectors once T13 delivers it", () => {
    expect(navItems.find((item) => item.label === "Vector Explorer")).toMatchObject({ href: "/vectors", enabled: true });
  });
});

describe("Prompt Studio", () => {
  test("Prompt Studio is enabled at /prompts once T05 delivers it", () => {
    const item = navItems.find((entry) => entry.label === "Prompt Studio");
    expect(item).toMatchObject({ href: "/prompts", enabled: true });
  });
});

describe("Pipeline Explorer", () => {
  test("Pipeline Explorer is enabled at /pipeline once T07 delivers the run wizard", () => {
    expect(navItems.find((entry) => entry.label === "Pipeline Explorer")).toMatchObject({ href: "/pipeline", enabled: true });
  });
});

describe("Overview", () => {
  test("Overview is enabled at /overview and, being first, is the landing screen", () => {
    expect(navItems.find((entry) => entry.label === "Overview")).toMatchObject({ href: "/overview", enabled: true });
    expect(homeItem.href).toBe("/overview");
  });
});

describe("Evaluations", () => {
  test("Evaluations is enabled at /evaluations once T16 delivers the dataset screens", () => {
    expect(navItems.find((entry) => entry.label === "Evaluations")).toMatchObject({ href: "/evaluations", enabled: true });
  });
});

describe("Pipeline Configuration", () => {
  test("Pipeline Configuration is a sub-item listed right under Pipeline Explorer", () => {
    const at = navItems.findIndex((entry) => entry.label === "Pipeline Explorer");
    expect(navItems[at + 1]).toMatchObject({ label: "Pipeline Configuration", href: "/configuration", parent: "/pipeline" });
  });
});

describe("Chat Playground", () => {
  test("Chat Playground is second in the menu, right after Overview", () => {
    expect(navItems.slice(0, 2).map((entry) => entry.label)).toEqual(["Overview", "Chat Playground"]);
  });
});

describe("Embeddings", () => {
  test("Embeddings is enabled at /embeddings", () => {
    expect(navItems.find((entry) => entry.label === "Embeddings")).toMatchObject({ href: "/embeddings", enabled: true });
  });
});
