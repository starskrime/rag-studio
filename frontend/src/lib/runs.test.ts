// Purpose: protects the live-run folding rules (replay safety, latest progress, attempt choice) without a browser.
import { describe, expect, test } from "vitest";
import { applyEvents, keyFor, latestPerStage, prefillFromSnapshot, rerunHref, runProgress, stageChanges, stageCount, type RunEvent, type RunStage } from "@/lib/runs";

const event = (sequence: number, type: string, payload: RunEvent["payload"] = {}): RunEvent => ({ sequence, type, payload, created_at: "" });
const row = (stage: string, attempt: number): RunStage => ({ id: `${stage}-${attempt}`, stage, attempt, status: "completed", counts: null, artifact_refs: null, started_at: null, finished_at: null, duration_ms: null, error: null });

describe("applyEvents", () => {
  const start = { last: 0, progress: {} };

  test("ignores duplicates and out-of-order replays", () => {
    const once = applyEvents(start, [event(1, "chunk.progress", { stage: "chunk", done: 1 }), event(2, "chunk.progress", { stage: "chunk", done: 2 })]);
    expect(applyEvents(once, [event(1, "chunk.progress", { stage: "chunk", done: 1 }), event(2, "chunk.progress", { stage: "chunk", done: 2 })])).toBe(once);
  });

  test("keeps the highest sequence and the latest progress per stage", () => {
    const state = applyEvents(start, [
      event(3, "chunk.progress", { stage: "chunk", done: 3 }),
      event(1, "chunk.progress", { stage: "chunk", done: 1 }),
      event(2, "chunk.progress", { stage: "embed", done: 9, total: 12 }),
      event(4, "stage.updated"),
    ]);
    expect(state).toEqual({ last: 4, progress: { chunk: { done: 3 }, embed: { done: 9, total: 12 } } });
  });
});

describe("latestPerStage", () => {
  test("picks the highest attempt per stage and keeps the listed order", () => {
    const rows = [row("upload", 1), row("chunk", 1), row("chunk", 2), row("embed", 1)];
    expect(latestPerStage(rows).map((r) => r.id)).toEqual(["upload-1", "chunk-2", "embed-1"]);
  });
});

describe("keyFor", () => {
  const input = { documentVersionId: "v1", configVersionId: "c1", promptVersionIds: { search_text: "p1" } };

  test("keeps the key for identical inputs so a resubmit is the same request", () => {
    const first = keyFor(null, input);
    expect(keyFor(first, { ...input, promptVersionIds: { search_text: "p1" } })).toBe(first);
  });

  test("issues a new key when any input changes", () => {
    const first = keyFor(null, input);
    for (const changed of [{ ...input, documentVersionId: "v2" }, { ...input, configVersionId: "c2" }, { ...input, promptVersionIds: undefined }, { ...input, overrides: { chunking: { strategy: "basic" } } }]) {
      expect(keyFor(first, changed).key).not.toBe(first.key);
    }
  });
});

describe("stageCount", () => {
  const withCounts = (stage: string, counts: RunStage["counts"]) => ({ ...row(stage, 1), counts });

  test("reads the key of the named stage only, so a key two stages report cannot mix", () => {
    const rows = [withCounts("partition", { elements: 3, by_category: { Title: 1 } }), withCounts("chunk", { elements: 9, chunks: 4 })];
    expect(stageCount(rows, "partition", "elements")).toBe(3);
    expect(stageCount(rows, "chunk", "chunks")).toBe(4);
  });

  test("shows unavailable for object-valued, missing or unreported counts", () => {
    const rows = [withCounts("partition", { by_category: { Title: 1 } }), row("chunk", 1)];
    expect(stageCount(rows, "partition", "by_category")).toBe("unavailable");
    expect(stageCount(rows, "partition", "images")).toBe("unavailable");
    expect(stageCount(rows, "chunk", "chunks")).toBe("unavailable");
    expect(stageCount(rows, "embed", "chunks")).toBe("unavailable");
  });

  test("sums several keys, and is unavailable when one of them is missing, so a partial total never shows", () => {
    const rows = [withCounts("embed", { texts: 5, reused: 2 })];
    expect(stageCount(rows, "embed", "texts", "reused")).toBe(7);
    expect(stageCount(rows, "embed", "texts", "cached")).toBe("unavailable");
  });
});

const at = (stage: string, status: RunStage["status"], attempt = 1): RunStage => ({ ...row(stage, attempt), status });

describe("stageChanges", () => {
  const before = [at("upload", "completed"), at("chunk", "running"), at("embed", "pending")];

  test("reports running to completed with the next stage starting", () => {
    expect(stageChanges(before, [at("upload", "completed"), at("chunk", "completed"), at("embed", "running")])).toEqual([
      { stage: "chunk", from: "running", to: "completed", attempt: 1 },
      { stage: "embed", from: "pending", to: "running", attempt: 1 },
    ]);
  });

  test("reports a failure", () => {
    expect(stageChanges(before, [at("upload", "completed"), at("chunk", "failed"), at("embed", "pending")])).toEqual([{ stage: "chunk", from: "running", to: "failed", attempt: 1 }]);
  });

  test("reports a retry that starts attempt 2 on the same stage", () => {
    const failed = [at("chunk", "failed")];
    expect(stageChanges(failed, [at("chunk", "failed"), at("chunk", "running", 2)])).toEqual([{ stage: "chunk", from: "failed", to: "running", attempt: 2 }]);
  });

  test("is silent on the first load and when nothing changed", () => {
    expect(stageChanges(undefined, before)).toEqual([]);
    expect(stageChanges(before, [...before])).toEqual([]);
  });
});

describe("runProgress", () => {
  test("points at the first unfinished stage and counts the finished ones before it", () => {
    const progress = runProgress([at("upload", "completed"), at("chunk", "running"), at("embed", "pending")]);
    expect(progress).toMatchObject({ done: 1, total: 3, line: "Stage 2 of 3 · Chunk running" });
    expect(progress.focus.stage).toBe("chunk");
  });

  test("reads complete when every stage finished", () => {
    expect(runProgress([at("upload", "completed"), at("chunk", "skipped")])).toMatchObject({ done: 2, line: "All 2 stages completed" });
  });
});

describe("rerun", () => {
  test("pre-fills the wizard with the past run's config, prompt and only the overridable groups", () => {
    const canonical = {
      config: { profile_id: "p1", version_id: "c1" },
      prompts: { search_text: { version_id: "pv1" } },
      overrides: { chunking: { max_characters: 900 }, embedding: { model: "conn:lab", dimensions: null }, summarize: { search_text_prompt: "pv1" } },
    };
    expect(prefillFromSnapshot(canonical)).toEqual({ profileId: "p1", configVersionId: "c1", promptVersionId: "pv1", overrides: { chunking: { max_characters: 900 }, embedding: { model: "conn:lab", dimensions: null } } });
  });

  test("leaves overrides empty when the past run had none", () => {
    const canonical = { config: { profile_id: "p1", version_id: "c1" }, prompts: { search_text: { version_id: "pv1" } }, overrides: null };
    expect(prefillFromSnapshot(canonical).overrides).toBeUndefined();
  });

  test("links to the setup wizard for the same document version and snapshot", () => {
    expect(rerunHref({ document_id: "d1", document_version_id: "v1", snapshot_id: "s1" })).toBe("/pipeline?document=d1&version=v1&snapshot=s1");
  });
});
