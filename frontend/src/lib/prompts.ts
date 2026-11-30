import { diffLines, diffWordsWithSpace } from "diff";
import { apiFetch, json, toQuery } from "@/lib/api";

export type Template = { system: string; user: string };
export type Variable = { name: string; required: boolean; untrusted: boolean };
export type Purpose = {
  purpose: string;
  label: string;
  description: string;
  variables: (Variable & { description: string })[];
};
export type Issue = { code: string; message: string; field: "system" | "user" | null; position: number | null };
export type VersionSummary = { id: string; revision: number; content_hash: string; created_at: string; note: string | null };
export type PromptVersion = VersionSummary & {
  prompt_id: string;
  parent_id: string | null;
  template: Template;
  variable_schema: Variable[];
};
export type PromptSummary = {
  id: string;
  purpose: string;
  name: string;
  description: string | null;
  archived_at: string | null;
  created_at: string;
  latest_version: VersionSummary;
  default_version_id: string | null;
};
export type PreviewResult = {
  valid: boolean;
  errors: Issue[];
  rendered: Template | null;
  fixed_boundary: string;
  variables: Variable[];
  sample_values_used: string[];
  token_estimate: { system: number; user: number; total: number; encoding: string; approximate: boolean } | null;
  token_estimate_unavailable_reason: string | null;
};
export const TEMPLATE_FIELDS = [
  { field: "system", label: "System prompt" },
  { field: "user", label: "User prompt" },
] as const;
export type Page<T> = { items: T[]; total: number; limit: number; offset: number };
export type PreviewBody = { purpose: string; template: Template } | { prompt_version_id: string };

export const promptKeys = {
  purposes: ["prompt-purposes"] as const,
  list: ["prompts"] as const,
  versions: (id: string) => ["prompts", id, "versions"] as const,
};

const path = (id: string) => `/prompts/${encodeURIComponent(id)}`;

export const listPurposes = () => apiFetch<Purpose[]>("/prompt-purposes");

export const listPrompts = () =>
  apiFetch<Page<PromptSummary>>(`/prompts?${toQuery({ include_archived: "true", limit: 200 })}`);

export const listVersions = (id: string) => apiFetch<Page<PromptVersion>>(`${path(id)}/versions?${toQuery({ limit: 200 })}`);

export const saveVersion = (
  id: string,
  body: {
    template?: Template;
    restore_from_version_id?: string;
    parent_id?: string;
    note?: string | null;
    expected_latest_id: string;
  },
) => apiFetch<PromptVersion>(`${path(id)}/versions`, json("POST", body));

export const previewTemplate = (body: PreviewBody) => apiFetch<PreviewResult>("/prompts/preview", json("POST", body));

export const createPrompt = (body: { purpose: string; name: string; description?: string | null }) =>
  apiFetch<PromptSummary>("/prompts", json("POST", body));

export const clonePrompt = (id: string, body: { name: string; version_id?: string }) =>
  apiFetch<PromptSummary>(`${path(id)}/clone`, json("POST", body));

export const archivePrompt = (id: string) => apiFetch<PromptSummary>(`${path(id)}/archive`, { method: "POST" });

export const setDefault = (purpose: string, versionId: string) =>
  apiFetch<{ purpose: string; prompt_version_id: string }>(
    `/prompt-defaults/${encodeURIComponent(purpose)}`,
    json("PUT", { prompt_version_id: versionId }),
  );

/** Issues for one field's editor; an issue without a field concerns both. */
export function issuesByField(issues: Issue[]): Record<"system" | "user", Issue[]> {
  return {
    system: issues.filter((issue) => issue.field !== "user"),
    user: issues.filter((issue) => issue.field !== "system"),
  };
}

export type DiffRow = {
  kind: "same" | "added" | "removed";
  text: string;
  /** Word-level pieces of a line that replaced (or was replaced by) another line. */
  parts?: { text: string; changed: boolean }[];
};

const lines = (value: string) => value.replace(/\n$/, "").split("\n");

/** Line diff of two texts; a removed line that is replaced by an added one carries word-level `parts` on both rows. */
export function diffRows(a: string, b: string): DiffRow[] {
  const changes = diffLines(a, b);
  const rows: DiffRow[] = [];
  for (let i = 0; i < changes.length; i++) {
    const change = changes[i];
    const next = changes[i + 1];
    if (!change.added && !change.removed) {
      rows.push(...lines(change.value).map((text): DiffRow => ({ kind: "same", text })));
    } else if (change.removed && next?.added) {
      const removed = lines(change.value);
      const added = lines(next.value);
      const paired = Math.min(removed.length, added.length);
      const removedRows: DiffRow[] = removed.map((text) => ({ kind: "removed", text }));
      const addedRows: DiffRow[] = added.map((text) => ({ kind: "added", text }));
      for (let line = 0; line < paired; line++) {
        const words = diffWordsWithSpace(removed[line], added[line]);
        removedRows[line].parts = words.filter((w) => !w.added).map((w) => ({ text: w.value, changed: !!w.removed }));
        addedRows[line].parts = words.filter((w) => !w.removed).map((w) => ({ text: w.value, changed: !!w.added }));
      }
      rows.push(...removedRows, ...addedRows);
      i++;
    } else {
      rows.push(...lines(change.value).map((text): DiffRow => ({ kind: change.added ? "added" : "removed", text })));
    }
  }
  return rows;
}

const MARKERS = { same: " ", added: "+", removed: "-" } as const;

/** The diff as plain unified text: one marker character per line, for copying and screen readers. */
export const toUnifiedText = (rows: DiffRow[]): string => rows.map((row) => MARKERS[row.kind] + row.text).join("\n");
