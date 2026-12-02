// Purpose: protects the status mapping and the rule that an unknown cost never reads as zero.
import { describe, expect, test } from "vitest";
import { applyProgress, EXPERIMENT_STATUSES, experimentStatus, formatCost, toExperimentInput, type BuilderForm, type ExperimentDetail, type VariantInput } from "@/lib/experiments";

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

describe("applyProgress", () => {
  const detail = { counts: { pending: 5, running: 0, succeeded: 0, failed: 0, cancelled: 0 }, cost_so_far: 0, planned: 5, variants: [{ id: "v" }], budget: { max_llm_calls: 9, llm_calls: 0, cost_ceiling_usd: null } } as unknown as ExperimentDetail;

  test("a progress payload replaces counts, spend and calls and keeps everything else", () => {
    const next = applyProgress(detail, { pending: 2, running: 1, succeeded: 2, failed: 0, cancelled: 0, cost_usd: "0.0125", llm_calls: 3 });
    expect(next.counts.succeeded).toBe(2);
    expect(next.cost_so_far).toBe(0.0125);
    expect(next.budget).toEqual({ max_llm_calls: 9, llm_calls: 3, cost_ceiling_usd: null });
    expect(next.planned).toBe(5);
    expect(next.variants).toBe(detail.variants);
  });

  test("an unpriced total stays null instead of becoming zero", () => {
    expect(applyProgress(detail, { pending: 0, running: 0, succeeded: 5, failed: 0, cancelled: 0, cost_usd: null, llm_calls: 5 }).cost_so_far).toBeNull();
  });
});

describe("toExperimentInput", () => {
  const variant: VariantInput = { label: "", index_variant_id: "i", retrieval_config_version_id: "r", query_rewrite_prompt_version_id: "", answer_prompt_version_id: "a", generation_config_version_id: "g" };
  const form: BuilderForm = { name: "n", datasetId: "d", datasetVersionId: "dv", repetitions: 2, caseConcurrency: 2, includeFollowups: true, costCeiling: "", maxLlmCalls: 50, judgePromptId: "jp", judgeConfigId: "jc", mode: "cartesian", base: variant, variants: [variant], factors: { answer_prompt_version_id: ["a", "a2"], query_rewrite_prompt_version_id: [""], generation_config_version_id: [] }, oneFactor: "index_variant_id" };

  test("cartesian sends the filled factors only, no-rewrite as null, a blank ceiling as null", () => {
    const input = toExperimentInput(form);
    expect(input.cost_ceiling_usd).toBeNull();
    expect(input.matrix).toMatchObject({ mode: "cartesian", factors: { answer_prompt_version_id: ["a", "a2"], query_rewrite_prompt_version_id: [null] } });
    expect(input.matrix).toHaveProperty("base.query_rewrite_prompt_version_id", null);
  });

  test("one_factor sends only the chosen factor", () => {
    const input = toExperimentInput({ ...form, mode: "one_factor", factors: { index_variant_id: ["i2"], answer_prompt_version_id: ["a2"] }, costCeiling: "1.5" });
    expect(input.matrix).toMatchObject({ mode: "one_factor", factors: { index_variant_id: ["i2"] } });
    expect(Object.keys((input.matrix as { factors: object }).factors)).toEqual(["index_variant_id"]);
    expect(input.cost_ceiling_usd).toBe(1.5);
  });
});
