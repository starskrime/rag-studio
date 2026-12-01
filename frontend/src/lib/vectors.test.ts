// Purpose: protects the record modality words and the rule that vector screens never call a distance a score or similarity.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { modalitiesOf } from "@/lib/vectors";

describe("modalitiesOf", () => {
  test("names every flagged modality and nothing else", () => {
    expect(modalitiesOf({ has_table: true, has_image: false, text_only: false })).toEqual(["table"]);
    expect(modalitiesOf({ text_only: true })).toEqual(["text_only"]);
  });
});

describe("vector screens copy", () => {
  test("no normalized, similarity or score wording next to distances", () => {
    const dir = join(__dirname, "../app/vectors");
    const files = [...readdirSync(dir).map((f) => join(dir, f)), join(__dirname, "vectors.ts")];
    for (const file of files) expect(readFileSync(file, "utf8"), file).not.toMatch(/normalized|similarity|score|relevance/i);
  });
});
