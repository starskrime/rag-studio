// Purpose: protects the selection states, especially that a failed query is "error", never "missing".
import { describe, expect, test } from "vitest";
import { resolveKbStatus } from "@/hooks/use-selected-kb";
import type { Kb } from "@/lib/api";

const kb: Kb = { id: "a", name: "A", description: null, created_at: "", updated_at: "" };
const loaded = { isPending: false, isError: false, items: [kb] };

describe("resolveKbStatus", () => {
  test("no id is none", () => {
    expect(resolveKbStatus(null, loaded)).toBe("none");
  });
  test("pending query is loading", () => {
    expect(resolveKbStatus("a", { isPending: true, isError: false, items: undefined })).toBe("loading");
  });
  test("a stale id with a failed query is error, not missing", () => {
    expect(resolveKbStatus("a", { isPending: false, isError: true, items: undefined })).toBe("error");
  });
  test("id absent from a loaded list is missing", () => {
    expect(resolveKbStatus("zzz", loaded)).toBe("missing");
  });
  test("id present is found", () => {
    expect(resolveKbStatus("a", loaded)).toBe("found");
  });
});
