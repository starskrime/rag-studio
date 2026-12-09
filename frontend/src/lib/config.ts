import { apiFetch, json, toQuery } from "@/lib/api";
import type { Page } from "@/lib/prompts";

export type Json = unknown;
export type Effective = Record<string, Json>;
export type FieldMeta = {
  path: string;
  group: string;
  name: string;
  type: string | null;
  enum: string[] | null;
  minimum: number | null;
  maximum: number | null;
  title: string | null;
  description: string;
  unit: string | null;
  requires_new_index_variant: boolean;
  prompt_purpose: string | null;
  model_kind: string | null;
  requires: string[] | null;
  model_field: string | null;
  enabled_when: Record<string, Json> | null;
  /** Absent for settings that must be chosen (the prompt selectors). */
  default?: Json;
  /** Chunking only: the strategies this setting belongs to. */
  variants?: string[];
};
export type CatalogModel = {
  id: string;
  kind: string;
  vision: boolean;
  structured_output: boolean;
  supports_temperature: boolean;
  verified: boolean;
  /** Local models ("llama.cpp") and connected servers ("openai-compatible"), with the fixed output size. */
  runtime?: string;
  dimensions?: number;
};
export type ConfigSchema = {
  groups: { key: string; title: string; order: number }[];
  ui_fields: FieldMeta[];
  chunking_defaults: Record<string, Effective>;
  model_catalog: CatalogModel[];
};
export type Profile = {
  id: string;
  name: string;
  parent_profile_id: string | null;
  created_at: string;
  latest_revision: number;
  latest_version_id: string;
  latest_hash: string;
};
export type ConfigVersion = {
  id: string;
  profile_id: string;
  revision: number;
  effective: Effective;
  hash: string;
  note: string | null;
  created_at: string;
};
export type Check = {
  valid: boolean;
  errors: { path: string; message: string; code: string }[];
  warnings: { path: string; message: string }[];
  disabled_fields: { path: string; reason: string }[];
};
export type Change = { path: string; group: string; a: Json; b: Json; unit: string | null; requires_new_index_variant: boolean };
export type Comparison = { changes: Change[]; requires_new_index_variant: boolean };

export const configKeys = {
  schema: ["config-schema"] as const,
  profiles: ["config-profiles"] as const,
  versions: (id: string) => ["config-profiles", id, "versions"] as const,
  compare: (a: string, b: string) => ["config-compare", a, b] as const,
  promptVersion: (id: string) => ["prompt-version", id] as const,
};

const profilePath = (id: string) => `/config-profiles/${encodeURIComponent(id)}`;

export const getSchema = () => apiFetch<ConfigSchema>("/config-schema");
export const listProfiles = () => apiFetch<Page<Profile>>(`/config-profiles?${toQuery({ limit: 200 })}`);
export const listConfigVersions = (id: string) =>
  apiFetch<Page<ConfigVersion>>(`${profilePath(id)}/versions?${toQuery({ limit: 200 })}`);
export const createProfile = (name: string) => apiFetch<Profile>("/config-profiles", json("POST", { name }));
export const cloneProfile = (id: string, body: { name: string; from_revision: number }) =>
  apiFetch<Profile>(`${profilePath(id)}/clone`, json("POST", body));
export const saveConfigVersion = (id: string, body: { effective: Effective; note: string | null; parent_revision: number }) =>
  apiFetch<ConfigVersion>(`${profilePath(id)}/versions`, json("POST", body));
export const resetProfile = (id: string) => apiFetch<ConfigVersion>(`${profilePath(id)}/reset`, { method: "POST" });
export const validateConfig = (effective: Effective) => apiFetch<Check>("/config/validate", json("POST", { effective }));
export const compareVersions = (a: string, b: string) =>
  apiFetch<Comparison>(`/config-versions/compare?${toQuery({ a, b })}`);

export function getPath(value: Json, path: string): Json {
  return path.split(".").reduce<Json>((node, key) => (node as Effective | undefined)?.[key], value);
}

/** A copy of `effective` with one dotted path replaced. */
export function setPath(effective: Effective, path: string, value: Json): Effective {
  const [key, ...rest] = path.split(".");
  return { ...effective, [key]: rest.length ? setPath((effective[key] ?? {}) as Effective, rest.join("."), value) : value };
}

/** Switching the chunking strategy replaces the whole group with that strategy's defaults. */
export const withStrategy = (schema: ConfigSchema, effective: Effective, strategy: string): Effective => ({
  ...effective,
  chunking: schema.chunking_defaults[strategy],
});

export type ControlKind = "prompt" | "model" | "enum" | "boolean" | "number" | "list" | "json" | "text";

export function controlKind(field: FieldMeta): ControlKind {
  if (field.prompt_purpose) return "prompt";
  if (field.model_kind) return "model";
  if (field.enum) return "enum";
  if (field.type === "boolean") return "boolean";
  if (field.type === "integer" || field.type === "number") return "number";
  if (field.type === "array") return "list";
  if (field.type === "object") return "json";
  return "text";
}

export type ShownField = FieldMeta & { disabledReason: string | null };

/**
 * The fields of one group for the current draft. Chunking shows only the selected strategy's settings;
 * an `enabled_when` setting stays visible but disabled, with the reason, while its condition is false.
 */
export function visibleFields(fields: FieldMeta[], draft: Effective, group: string): ShownField[] {
  const strategy = getPath(draft, "chunking.strategy");
  return fields
    .filter((field) => field.group === group && (!field.variants || field.variants.includes(strategy as string)))
    .map((field) => {
      const unmet = Object.entries(field.enabled_when ?? {}).find(([path, wanted]) => getPath(draft, path) !== wanted);
      return { ...field, disabledReason: unmet ? `Only applies when ${unmet[0]} is ${String(unmet[1])}.` : null };
    });
}

/** Chunking errors carry the strategy tag ("chunking.title.overlap"); drop it so they match a field path. */
const fieldPath = (path: string) => path.replace(/^chunking\.[a-z]+\.(?=.)/, "chunking.");

/** Messages keyed by the field path they concern; anything else lands under "". */
export function messagesByPath(items: { path: string; message: string }[], known: Set<string>): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const { path, message } of items) {
    const key = known.has(fieldPath(path)) ? fieldPath(path) : "";
    (out[key] ??= []).push(message);
  }
  return out;
}

export const sameConfig = (a: Effective, b: Effective) => JSON.stringify(a) === JSON.stringify(b);

export const show = (value: Json): string => (typeof value === "string" ? value : JSON.stringify(value) ?? "none");
