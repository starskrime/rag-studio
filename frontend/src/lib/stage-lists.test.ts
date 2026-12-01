// Purpose: protects which list a stage reads, the modality param rule and the skipped/processed labels (AC4, AC5).
import { describe, expect, test } from "vitest";
import { listSource, skipLabel } from "@/lib/stage-lists";

describe("listSource", () => {
  test("partition lists elements and chunk stages list chunks, both with the modality param", () => {
    expect(listSource("partition", "table")).toEqual({ kind: "elements", params: { modality: "table" } });
    expect(listSource("embed", "image")).toEqual({ kind: "chunks", params: { modality: "image" } });
  });

  test("modality all omits the param; upload and summarize use no modality filter", () => {
    expect(listSource("chunk", "all").params).toEqual({ modality: undefined });
    expect(listSource("summarize", "table")).toEqual({ kind: "representations", params: {} });
    expect(listSource("upload", "all").kind).toBe("upload");
  });
});

describe("skipLabel", () => {
  test("text-only skips are named as such and other reasons are shown readably", () => {
    expect(skipLabel({ status: "skipped", skip_reason: "text_only" })).toBe("Skipped (text-only)");
    expect(skipLabel({ status: "skipped", skip_reason: "diagnostic_empty" })).toBe("diagnostic empty");
  });

  test("completed, failed and not-reached outcomes", () => {
    expect(skipLabel({ status: "completed", skip_reason: null })).toBe("AI processed");
    expect(skipLabel({ status: "failed", skip_reason: null })).toBe("Failed");
    expect(skipLabel({ status: null, skip_reason: null })).toBeNull();
  });
});
