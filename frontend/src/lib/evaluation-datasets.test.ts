// Purpose: protects the local draft-versus-base summary shown in the "Save as new version" dialog.
import { describe, expect, test } from "vitest";
import { NEW_CASE, summarizeDraft, type EvalCase } from "@/lib/evaluation-datasets";

const make = (case_id: string, question = "q"): EvalCase => ({ ...NEW_CASE, case_id, question });

describe("summarizeDraft", () => {
  const base = [make("a"), make("b"), make("c")];

  test("an untouched draft has no changes", () => {
    expect(summarizeDraft(base, structuredClone(base))).toEqual({ added: 0, removed: 0, changed: 0 });
  });

  test("a new case id is added and a missing one is removed", () => {
    expect(summarizeDraft(base, [make("a"), make("b"), make("d")])).toEqual({ added: 1, removed: 1, changed: 0 });
  });

  test("an edited field counts the case as changed", () => {
    expect(summarizeDraft(base, [make("a"), make("b", "new"), make("c")])).toEqual({ added: 0, removed: 0, changed: 1 });
  });

  test("a reorder alone counts the moved cases as changed", () => {
    expect(summarizeDraft(base, [make("b"), make("a"), make("c")])).toEqual({ added: 0, removed: 0, changed: 2 });
  });

  test("key order inside a case does not count as a change", () => {
    const { case_id, question, ...rest } = make("a");
    expect(summarizeDraft([make("a")], [{ ...rest, question, case_id }])).toEqual({ added: 0, removed: 0, changed: 0 });
  });
});
