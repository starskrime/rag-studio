// Purpose: protects the rule that a missing measurement reads "unavailable", never 0.
import { expect, test } from "vitest";
import { formatMs } from "@/lib/overview";

test("formatMs shows unavailable for null and keeps a real zero", () => {
  expect(formatMs(null)).toBe("unavailable");
  expect(formatMs(0)).toBe("0 ms");
  expect(formatMs(120)).toBe("120 ms");
});
