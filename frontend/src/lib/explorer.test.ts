// Purpose: protects the URL-state helper, the reconnect backoff bounds and the tile sub-line rule (no invented percentages).
import { describe, expect, test } from "vitest";
import { boxStyle, formatDuration, nextDelay, stageLine, withParams } from "@/lib/explorer";
import type { RunStage } from "@/lib/runs";

const row = (counts: RunStage["counts"], duration_ms: number | null = null, status: RunStage["status"] = "running"): RunStage => ({
  id: "s", stage: "embed", attempt: 1, status, counts, artifact_refs: null, started_at: null, finished_at: null, duration_ms, error: null,
});

describe("withParams", () => {
  test("keeps unrelated params and replaces the patched one", () => {
    expect(withParams("run=r1&kb=k1&stage=chunk", { stage: "embed" })).toBe("run=r1&kb=k1&stage=embed");
  });

  test("drops empty, undefined and default values", () => {
    expect(withParams("run=r1&stage=chunk&item=i", { stage: undefined, item: "" })).toBe("run=r1");
    expect(withParams("run=r1", { modality: "all" }, { modality: "all" })).toBe("run=r1");
  });
});

describe("nextDelay", () => {
  test("grows with the attempt and stays within 500 ms and 30 s", () => {
    expect(nextDelay(0, 0)).toBe(500);
    expect(nextDelay(2, 1)).toBe(4000);
    for (const attempt of [0, 3, 10, 50]) {
      for (const random of [0, 0.5, 1]) {
        const delay = nextDelay(attempt, random);
        expect(delay).toBeGreaterThanOrEqual(500);
        expect(delay).toBeLessThanOrEqual(30_000);
      }
    }
  });
});

describe("formatDuration", () => {
  test("shows seconds under a minute and minutes from there, never 60 seconds", () => {
    expect(formatDuration(0)).toBe("0.0 s");
    expect(formatDuration(1200)).toBe("1.2 s");
    expect(formatDuration(59_970)).toBe("1 min 0 s");
    expect(formatDuration(125_400)).toBe("2 min 5 s");
  });
});

describe("stageLine", () => {
  test("shows done/total only when both counts exist", () => {
    expect(stageLine(row({ done: 3, total: 8 }))).toBe("3/8");
    expect(stageLine(row({ done: 3 }, 1200))).toBe("1.2 s");
  });

  test("falls back to the status text and never emits a percent sign", () => {
    expect(stageLine(row(null, null, "pending"))).toBe("Waiting");
    expect(stageLine(row({ done: 1, total: 2 }))).not.toContain("%");
  });

  test("a running stage shows live stream progress, else the seconds since it started", () => {
    const running = { ...row(null), started_at: "2026-12-06T10:00:00Z" };
    const now = Date.parse("2026-12-06T10:00:41.9Z");
    expect(stageLine(running, { done: 12, total: 36 }, now)).toBe("12/36");
    expect(stageLine(running, { done: 12 }, now)).toBe("41 s");
    expect(stageLine(running, undefined, now)).toBe("41 s");
    expect(stageLine(row(null, 1200, "completed"), { done: 12, total: 36 }, now)).toBe("1.2 s");
  });
});

describe("boxStyle", () => {
  test("maps page fractions to percentage strings", () => {
    expect(boxStyle([0.1, 0.2, 0.6, 0.45])).toEqual({ left: "10%", top: "20%", width: "50%", height: "25%" });
  });

  test("clamps a box that leaves the page", () => {
    expect(boxStyle([-0.1, 0.5, 1.2, 1.5])).toEqual({ left: "0%", top: "50%", width: "100%", height: "50%" });
  });
});
