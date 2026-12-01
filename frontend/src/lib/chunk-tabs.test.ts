// Purpose: protects the chunk inspector's URL tab fallback and the 16-value embedding preview format.
import { expect, test } from "vitest";
import { previewValues, tabFromParam } from "@/lib/explorer";

test("tabFromParam falls back to original for unknown or missing values", () => {
  expect(tabFromParam("chroma")).toBe("chroma");
  expect(tabFromParam("bogus")).toBe("original");
  expect(tabFromParam(null)).toBe("original");
});

test("previewValues formats to four decimals", () => {
  expect(previewValues([0.123456, -1])).toEqual(["0.1235", "-1.0000"]);
});
