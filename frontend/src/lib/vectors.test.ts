// Purpose: protects the record modality words and the rule that vector screens never call a distance a score or similarity.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { barWidth, distanceLabel, modalitiesOf, pagesLabel } from "@/lib/vectors";

describe("modalitiesOf", () => {
  test("names every flagged modality and nothing else", () => {
    expect(modalitiesOf({ has_table: true, has_image: false, text_only: false })).toEqual(["table"]);
    expect(modalitiesOf({ text_only: true })).toEqual(["text_only"]);
  });
});

describe("distance wording and bar scale", () => {
  test("the label is built from the metric name the server reports", () => {
    expect(distanceLabel("cosine")).toBe("Distance (cosine, lower is closer)");
    expect(distanceLabel("l2")).toBe("Distance (l2, lower is closer)");
  });
  test("bars are relative to the largest distance shown", () => {
    expect(barWidth(0, 0.8)).toBe(0);
    expect(barWidth(0.8, 0.8)).toBe(1);
    expect(barWidth(0.4, 0.8)).toBe(0.5);
    expect(barWidth(0, 0)).toBe(0);
  });
});

describe("pagesLabel", () => {
  test("one page, a range, and none", () => {
    expect(pagesLabel([3])).toBe("p.3");
    expect(pagesLabel([3, 4])).toBe("p.3-4");
    expect(pagesLabel([])).toBe("");
  });
});

describe("vector screens copy", () => {
  test("no normalized, score or relevance wording, and similarity only in the Similarity search heading", () => {
    const dir = join(__dirname, "../app/vectors");
    const files = [...readdirSync(dir).map((f) => join(dir, f)), join(__dirname, "vectors.ts")];
    for (const file of files) expect(readFileSync(file, "utf8"), file).not.toMatch(/normalized|similarity score|score %|relevance|\bscores?\b/i);
    for (const file of files) expect(readFileSync(file, "utf8").replaceAll("Similarity search", ""), file).not.toMatch(/similarity/i);
  });
});
