// Purpose: protects the rule that decides when a previewed model may be downloaded.
import { describe, expect, test } from "vitest";
import { type ModelPreview, downloadBlocker } from "@/lib/embeddings";

const base: ModelPreview = { repo_id: "o/m", revision: "abc", catalog_id: "local:o/m", dimensions: 384, max_input_tokens: 128, size_bytes: 1, license: "apache-2.0", license_needs_accept: false, gated: false };

describe("downloadBlocker", () => {
  test("an open-license public repo downloads at once", () => {
    expect(downloadBlocker(base, false, false)).toBeNull();
  });
  test("a license outside the allowlist waits for acceptance", () => {
    const p = { ...base, license: "llama3", license_needs_accept: true };
    expect(downloadBlocker(p, false, false)).toContain("llama3");
    expect(downloadBlocker(p, true, false)).toBeNull();
  });
  test("a gated repo needs the server token", () => {
    const p = { ...base, gated: true };
    expect(downloadBlocker(p, false, false)).toContain("HF_TOKEN");
    expect(downloadBlocker(p, false, true)).toBeNull();
  });
});
