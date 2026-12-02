// Purpose: protects the rule that unavailable metrics are never shown as zero, the nulls-last sort and the chart text alternative.
import { describe, expect, test } from "vitest";
import { chartAlt, configDiff, formatMetric, reviewPayload, shortHash, shownLabel, sortVariants, type MetricObject, type VariantResult } from "@/lib/evaluation-results";

const metric = (value: number | null, reason: string | null = null): MetricObject => ({ value, n: 1, denominator: 1, kind: "deterministic", unavailable_reason: reason });
const variant = (label: string, mrr: number | null, reason: string | null = null) =>
  ({ label, k_primary: 5, metrics: { mrr: metric(mrr, reason) } }) as unknown as VariantResult;
const vs = [variant("a", 0.5), variant("b", null, "no_applicable_cases"), variant("c", 0.9)];

describe("formatMetric", () => {
  test("null prints unavailable with its reason, never 0", () => {
    expect(formatMetric(metric(null, "judge_not_run"), "ratio")).toEqual({ text: "unavailable", title: "judge_not_run" });
    expect(formatMetric(metric(0), "ratio").text).toBe("0.0%");
  });
  test("ratio, latency, cost and count formats", () => {
    expect([formatMetric(metric(0.6667), "ratio").text, formatMetric(metric(12.4), "ms").text, formatMetric(metric(0.01234), "usd").text, formatMetric(metric(1500), "count").text]).toEqual(["66.7%", "12 ms", "$0.0123", "1500"]);
  });
});

describe("sortVariants", () => {
  test("unavailable variants come last in both orders", () => {
    expect(sortVariants(vs, "mrr", "asc").map((v) => v.label)).toEqual(["a", "c", "b"]);
    expect(sortVariants(vs, "mrr", "desc").map((v) => v.label)).toEqual(["c", "a", "b"]);
  });
});

describe("chartAlt", () => {
  test("lists values and the unavailable variants with their reasons", () => {
    expect(chartAlt(vs, "mrr")).toBe("Bar chart of MRR by variant. a: 50.0%; b: unavailable (no_applicable_cases); c: 90.0%.");
  });
});

test("shortHash keeps the first 8 characters", () => {
  expect(shortHash("0123456789abcdef")).toBe("01234567");
});

describe("configDiff", () => {
  test("lists changed, added and removed dotted keys only, and nothing when identical", () => {
    const a = { generation: { temperature: 0, top_k: 5 }, retrieval: { mode: "dense" } };
    const b = { generation: { temperature: 0.5, top_k: 5 }, extra: { x: 1 } };
    expect(configDiff(a, b)).toEqual([
      { key: "extra.x", before: undefined, after: 1 },
      { key: "generation.temperature", before: 0, after: 0.5 },
      { key: "retrieval.mode", before: "dense", after: undefined },
    ]);
    expect(configDiff(a, a)).toEqual([]);
  });
});

describe("blind review", () => {
  const v = { label: "Dense", blind_label: "Variant A" };
  test("the blind label shows until Reveal, then the real label", () => {
    expect([shownLabel(v, false), shownLabel(v, true)]).toEqual(["Variant A", "Dense"]);
  });
  test("reviewPayload sends only the touched fields and keeps a score of 0", () => {
    expect(reviewPayload({ correctness: 0, note: " " })).toEqual({ correctness: 0 });
    expect(reviewPayload({ faithfulness: 2, note: " ok " })).toEqual({ faithfulness: 2, note: "ok" });
  });
});
