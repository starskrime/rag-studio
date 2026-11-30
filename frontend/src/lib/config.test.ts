import { describe, expect, it } from "vitest";
import { controlKind, messagesByPath, setPath, visibleFields, type FieldMeta } from "./config";

const base = {
  path: "",
  group: "chunking",
  name: "",
  type: "integer",
  enum: null,
  minimum: null,
  maximum: null,
  title: null,
  description: "d",
  unit: null,
  requires_new_index_variant: false,
  prompt_purpose: null,
  model_kind: null,
  requires: null,
  model_field: null,
  enabled_when: null,
} satisfies FieldMeta;
const field = (path: string, extra: Partial<FieldMeta> = {}): FieldMeta => ({ ...base, path, name: path.split(".")[1], group: path.split(".")[0], ...extra });

describe("visibleFields", () => {
  const fields = [
    field("chunking.strategy", { variants: ["title", "count"] }),
    field("chunking.max_characters", { variants: ["title"] }),
    field("chunking.target_count", { variants: ["count"] }),
    field("partition.infer_table_structure", { enabled_when: { "partition.strategy": "hi_res" } }),
  ];

  it("shows only the selected chunking strategy's fields", () => {
    const shown = visibleFields(fields, { chunking: { strategy: "count" } }, "chunking").map((f) => f.path);
    expect(shown).toEqual(["chunking.strategy", "chunking.target_count"]);
  });

  it("keeps an enabled_when field, disabled with the reason, while its condition is false", () => {
    const [shown] = visibleFields(fields, { partition: { strategy: "fast" } }, "partition");
    expect(shown.disabledReason).toContain("partition.strategy");
    expect(visibleFields(fields, { partition: { strategy: "hi_res" } }, "partition")[0].disabledReason).toBeNull();
  });
});

it("maps ui_fields types to control kinds", () => {
  expect(controlKind(field("a.b", { prompt_purpose: "answer", type: "string" }))).toBe("prompt");
  expect(controlKind(field("a.b", { model_kind: "chat", type: "string" }))).toBe("model");
  expect(controlKind(field("a.b", { enum: ["x"], type: "string" }))).toBe("enum");
  expect(controlKind(field("a.b", { type: "boolean" }))).toBe("boolean");
  expect(controlKind(field("a.b", { type: "number" }))).toBe("number");
  expect(controlKind(field("a.b", { type: "array" }))).toBe("list");
});

it("setPath replaces one nested value without touching the source", () => {
  const source = { a: { b: 1, c: 2 } };
  expect(setPath(source, "a.b", 5)).toEqual({ a: { b: 5, c: 2 } });
  expect(source.a.b).toBe(1);
});

it("messagesByPath drops the chunking strategy tag and files unknown paths under an empty key", () => {
  const out = messagesByPath(
    [
      { path: "chunking.title.overlap", message: "m1" },
      { path: "chunking.title", message: "m2" },
    ],
    new Set(["chunking.overlap"]),
  );
  expect(out).toEqual({ "chunking.overlap": ["m1"], "": ["m2"] });
});
