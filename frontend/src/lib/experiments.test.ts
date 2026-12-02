// Purpose: protects the status mapping and the rule that an unknown cost never reads as zero.
import { describe, expect, test } from "vitest";
import { EXPERIMENT_STATUSES, experimentStatus, formatCost } from "@/lib/experiments";

describe("experimentStatus", () => {
  test("every backend status maps to a badge state with its own label", () => {
    expect(EXPERIMENT_STATUSES.map((s) => experimentStatus(s).status)).toEqual([
      "pending", "pending", "running", "completed", "retrying", "cancelled", "retrying", "failed",
    ]);
    expect(experimentStatus("budget_stopped").label).toBe("Budget stopped");
  });
});

describe("formatCost", () => {
  test("null is unavailable and zero stays a real zero", () => {
    expect(formatCost(null)).toBe("unavailable");
    expect(formatCost(0)).toBe("$0.0000");
  });
});
