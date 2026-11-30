// Purpose: protects the live-run folding rules (replay safety, latest progress, attempt choice) without a browser.
import { describe, expect, test } from "vitest";
import { applyEvents, keyFor, latestPerStage, total, type RunEvent, type RunStage } from "@/lib/runs";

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
      event(2, "chunk.progress", { stage: "embed", done: 9 }),
      event(4, "stage.updated"),
    ]);
    expect(state).toEqual({ last: 4, progress: { chunk: 3, embed: 9 } });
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

describe("total", () => {
  const withCounts = (counts: RunStage["counts"]) => ({ ...row("partition", 1), counts });

  test("sums numeric counts across stages, skips object-valued ones and shows - when unreported", () => {
    const rows = [withCounts({ elements: 3, by_category: { Title: 1 } }), withCounts({ elements: 4 }), row("chunk", 1)];
    expect(total(rows, "elements")).toBe(7);
    expect(total(rows, "by_category")).toBe("-");
    expect(total(rows, "images")).toBe("-");
  });
});
