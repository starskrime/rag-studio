// Purpose: protects the chat stream reducer (replay safety, delta assembly, terminal states) and the streaming math guard.
import { describe, expect, test } from "vitest";
import { applyChatEvent, holdUnterminatedMath, initialStream, toBoxes, type ChatEvent } from "@/lib/chat";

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
  test.each([
    ["a \\(x\\) b \\(\\frac{1}{", "a \\(x\\) b "],
    ["a\n\\[\ny\n=\n", "a\n"],
    ["a $$x^2$$ b $$y", "a $$x^2$$ b "],
    ["a \\(x\\", "a "],
    ["a \\", "a "],
    ["`\\(` then \\(x", "`\\(` then "],
    ["\\\\(c) \\(x", "\\\\(c) "],
  ])("hides the unfinished formula at the end of %j", (text, shown) => {
    expect(holdUnterminatedMath(text)).toBe(shown);
  });
  test.each([
    "plain [1](x) costs $5 or $10",
    "$$x$$ \\(y\\) \\[z\\]",
    "`\\(x",
    "`a` and `\\(x`",
    "```tex\n\\[\nx",
    "~~~\n$$x",
    "\\\\(c",
    "never closed \\(x\n\nnext paragraph",
    "never closed \\[x\n\nnext paragraph",
    "never closed $$x\n\nnext paragraph",
  ])("leaves %j alone", (text) => {
    expect(holdUnterminatedMath(text)).toBe(text);
  });
});

describe("toBoxes", () => {
  test("maps fractions to PDF boxes and skips a box with a null coordinate", () => {
    const bbox_frac = [
      { element_id: "e1", page: 3, x0: 0.1, y0: 0.2, x1: 0.5, y1: 0.4 },
      { element_id: "e2", page: 3, x0: null, y0: 0.2, x1: 0.5, y1: 0.4 },
    ] as unknown as Parameters<typeof toBoxes>[0]["bbox_frac"];
    expect(toBoxes({ bbox_frac })).toEqual([{ id: "e1", page: 3, frac: [0.1, 0.2, 0.5, 0.4] }]);
  });
  test("a non-PDF or box-less citation gives no boxes", () => {
    expect(toBoxes({ bbox_frac: [] })).toEqual([]);
  });
});
