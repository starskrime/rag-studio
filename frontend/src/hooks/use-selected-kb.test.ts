// Purpose: protects the selection states, especially that only a 404 is "missing" and any other failure is "error".
import { describe, expect, test } from "vitest";
import { resolveKbStatus } from "@/hooks/use-selected-kb";
import { ApiError } from "@/lib/api";

const failure = (status: number) => new ApiError("x", status, "code", "cid");

describe("resolveKbStatus", () => {
  test("no id is none", () => {
    expect(resolveKbStatus(null, { isPending: true, error: null })).toBe("none");
  });
  test("pending query is loading", () => {
    expect(resolveKbStatus("a", { isPending: true, error: null })).toBe("loading");
  });
  test("a 404 is missing", () => {
    expect(resolveKbStatus("a", { isPending: false, error: failure(404) })).toBe("missing");
  });
  test("a server failure is error, not missing", () => {
    expect(resolveKbStatus("a", { isPending: false, error: failure(500) })).toBe("error");
  });
  test("a loaded knowledge base is found", () => {
    expect(resolveKbStatus("a", { isPending: false, error: null })).toBe("found");
  });
});
