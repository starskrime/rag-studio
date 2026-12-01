// Purpose: protects the chat stream reducer (replay safety, delta assembly, terminal states) and the streaming math guard.
import { describe, expect, test } from "vitest";
import { applyChatEvent, holdUnterminatedMath, initialStream, type ChatEvent } from "@/lib/chat";

const ev = (sequence: number, type: string, payload: unknown): ChatEvent => ({ sequence, type, payload, created_at: "" }) as ChatEvent;

describe("applyChatEvent", () => {
  test("builds text from deltas and ignores replayed sequences", () => {
    let s = initialStream;
    for (const e of [ev(1, "delta", { text: "Hel" }), ev(2, "delta", { text: "lo" }), ev(2, "delta", { text: "lo" }), ev(1, "delta", { text: "Hel" })]) s = applyChatEvent(s, e);
    expect(s.text).toBe("Hello");
    expect(s.last).toBe(2);
    expect(s.status).toBe("streaming");
  });
  test("stores retrieval sources, citations and warnings", () => {
    let s = applyChatEvent(initialStream, ev(1, "retrieval", { retrieval_run_id: "r", sources: [{ source_id: "S1" }] }));
    s = applyChatEvent(s, ev(2, "citations", { citations: [{ source_id: "S1" }], warnings: [{ source_id: "S9" }] }));
    expect(s.sources.map((x) => x.source_id)).toEqual(["S1"]);
    expect(s.citations).toHaveLength(1);
    expect(s.warnings).toHaveLength(1);
  });
  test("final replaces the content and completes", () => {
    let s = applyChatEvent(initialStream, ev(1, "delta", { text: "partial" }));
    s = applyChatEvent(s, ev(2, "final", { message: { id: "m", content: "full answer", status: "completed" } }));
    expect(s.text).toBe("full answer");
    expect(s.status).toBe("completed");
  });
  test("error sets the failed status and keeps the partial text", () => {
    let s = applyChatEvent(initialStream, ev(1, "delta", { text: "part" }));
    s = applyChatEvent(s, ev(2, "error", { code: "x", message: "boom", correlation_id: "c" }));
    expect(s.status).toBe("failed");
    expect(s.text).toBe("part");
    expect(s.error?.correlation_id).toBe("c");
  });
});

describe("holdUnterminatedMath", () => {
  test("escapes the last $$ when the count is odd", () => {
    expect(holdUnterminatedMath("a $$x^2$$ b $$y")).toBe("a $$x^2$$ b \\$\\$y");
  });
  test("leaves balanced and math-free text alone", () => {
    expect(holdUnterminatedMath("$$x$$")).toBe("$$x$$");
    expect(holdUnterminatedMath("plain")).toBe("plain");
  });
});
