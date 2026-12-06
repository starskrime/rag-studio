// Purpose: keeps screens on the M3 tokens in globals.css: no hard-coded hex colours or arbitrary radii.
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { expect, test } from "vitest";

const src = join(__dirname, "..");
// The dialog's 28px is M3's extra-large shape, the one radius the theme scale does not hold.
const offToken = /(?:bg|text|border|fill|stroke|from|to|via)-\[#[0-9a-fA-F]{3,8}\]|rounded-\[(?!28px\])/;

test("screens use tokens, not hard-coded colours or radii", () => {
  const files = readdirSync(src, { recursive: true, encoding: "utf8" }).filter(
    (f) => /\.tsx?$/.test(f) && !f.endsWith(".test.ts"),
  );
  const offenders = files.filter((f) => offToken.test(readFileSync(join(src, f), "utf8")));
  expect(offenders.map((f) => relative(src, join(src, f)))).toEqual([]);
});
