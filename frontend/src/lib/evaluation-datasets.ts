import { apiFetch, json, toQuery } from "@/lib/api";
import type { Page } from "@/lib/prompts";

// Vocabularies mirror backend/app/models.py MODALITIES and DIFFICULTIES.
export const MODALITIES = ["text", "diagram", "formula", "table", "cross_section", "mixed", "none"] as const;
export const DIFFICULTIES = ["easy", "medium", "hard"] as const;

export type Dataset = { id: string; name: string; description: string; created_at: string; archived_at: string | null };
export type DatasetVersion = {
  id: string;
  dataset_id: string;
  revision: number;
  parent_version_id: string | null;
  content_hash: string;
  note: string;
  created_at: string;
  case_count: number;
  answerable_count: number;
};
export type DatasetListItem = Dataset & { latest_version: DatasetVersion | null };
export type ImportIssue = { row: number | null; field: string | null; code: string; message: string };
/** The fields of an imported case the preview shows. */
export type PreviewCase = { case_id: string; question: string; modality: string; difficulty: string; answerable: boolean };
export type DryRun = {
  valid: boolean;
  case_count: number;
  errors: ImportIssue[];
  preview: PreviewCase[];
  identical_to_revision: number | null;
};
export type Created = { dataset: Dataset; version: DatasetVersion; created: boolean };

export type Anchor = {
  document_sha256: string;
  page: number | null;
  section: string | null;
  element: { kind: "figure" | "table" | "equation" | "text"; label: string | null } | null;
  bbox: { x0: number; y0: number; x1: number; y1: number } | null;
  quote: string | null;
};
export type EvalCase = {
  case_id: string;
  question: string;
  expected_answer: string;
  answer_criteria: string[];
  evidence_anchors: Anchor[];
  modality: (typeof MODALITIES)[number];
  category: string;
  difficulty: (typeof DIFFICULTIES)[number];
  answerable: boolean;
  parent_case_id: string | null;
};
export type ManifestEntry = { document_sha256: string; filename: string; format: "pdf" | "docx" | "html" | "txt"; source_uri?: string | null };
export type Rubric = { correctness: string; faithfulness: string; abstention: string };
export type VersionDetail = Omit<DatasetVersion, "case_count" | "answerable_count"> & {
  name: string;
  description: string;
  source_manifest: ManifestEntry[];
  rubric: Rubric;
  cases: EvalCase[];
};
export type DatasetDiff = {
  added: string[];
  removed: string[];
  changed: { case_id: string; fields: Record<string, { before: unknown; after: unknown }> }[];
  unchanged_count: number;
  manifest_changed: boolean;
  rubric_changed: boolean;
};

/** Defaults of a case added in the editor; the case_id is generated. */
export const NEW_CASE: Omit<EvalCase, "case_id"> = {
  question: "",
  expected_answer: "",
  answer_criteria: [],
  evidence_anchors: [],
  modality: "text",
  category: "general",
  difficulty: "medium",
  answerable: true,
  parent_case_id: null,
};

export const evalKeys = {
  list: (params: { includeArchived: boolean; offset: number }) => ["evaluation-datasets", params] as const,
  all: ["evaluation-datasets"] as const,
  dataset: (datasetId: string) => ["evaluation-datasets", datasetId] as const,
  versions: (datasetId: string) => ["evaluation-datasets", datasetId, "versions"] as const,
  version: (datasetId: string, versionId: string) => ["evaluation-datasets", datasetId, "version", versionId] as const,
  diff: (datasetId: string, versionId: string, against: string) => ["evaluation-datasets", datasetId, "diff", versionId, against] as const,
};

const stable = (value: unknown) =>
  JSON.stringify(value, (_key, v) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v));

/** What saving the draft would change against its base, by case_id; a case that moved counts as changed (position is content). */
export function summarizeDraft(base: EvalCase[], draft: EvalCase[]) {
  const before = new Map(base.map((c, index) => [c.case_id, { index, text: stable(c) }]));
  const after = new Set(draft.map((c) => c.case_id));
  return {
    added: draft.filter((c) => !before.has(c.case_id)).length,
    removed: base.filter((c) => !after.has(c.case_id)).length,
    changed: draft.filter((c, index) => {
      const old = before.get(c.case_id);
      return old && (old.index !== index || old.text !== stable(c));
    }).length,
  };
}

export const listDatasets = (params: { limit: number; offset: number; includeArchived: boolean }) =>
  apiFetch<Page<DatasetListItem>>(
    `/evaluation-datasets?${toQuery({ limit: params.limit, offset: params.offset, include_archived: String(params.includeArchived) })}`,
  );

/** The multipart import call; the browser sets the Content-Type boundary, so none is set here. */
export function importFile<T extends DryRun | Created>(fields: {
  file: File;
  format: "json" | "csv";
  name?: string;
  note?: string;
  dryRun: boolean;
  datasetId?: string;
}) {
  const form = new FormData();
  form.set("file", fields.file);
  form.set("format", fields.format);
  form.set("dry_run", String(fields.dryRun));
  if (fields.name) form.set("name", fields.name);
  if (fields.note) form.set("note", fields.note);
  if (fields.datasetId) form.set("dataset_id", fields.datasetId);
  return apiFetch<T>("/evaluation-datasets/import", { method: "POST", body: form });
}

export function importSeed() {
  const form = new FormData();
  form.set("seed", "transformer-v1");
  return apiFetch<Created>("/evaluation-datasets/import", { method: "POST", body: form });
}

const datasetPath = (datasetId: string) => `/evaluation-datasets/${encodeURIComponent(datasetId)}`;

/** A dataset made in the UI starts with no version; its first case list is saved as revision 1. */
export const createDataset = (body: { name: string; description: string }) =>
  apiFetch<{ dataset: Dataset }>("/evaluation-datasets", json("POST", body));

export const getDataset = (datasetId: string) => apiFetch<Dataset>(datasetPath(datasetId));

export const listVersions = (datasetId: string) => apiFetch<Page<DatasetVersion>>(`${datasetPath(datasetId)}/versions?limit=200`);

export const getVersion = (datasetId: string, versionId: string) =>
  apiFetch<VersionDetail>(`${datasetPath(datasetId)}/versions/${encodeURIComponent(versionId)}`);

/** `against` is the older side: the diff reads "what changed from `against` to `versionId`". */
export const getDiff = (datasetId: string, versionId: string, against: string) =>
  apiFetch<DatasetDiff>(`${datasetPath(datasetId)}/versions/${encodeURIComponent(versionId)}/diff?${toQuery({ against })}`);

export const saveVersion = (
  datasetId: string,
  body: { parent_version_id: string | null; cases: EvalCase[]; source_manifest: ManifestEntry[]; rubric: Rubric; note: string },
) => apiFetch<DatasetVersion>(`${datasetPath(datasetId)}/versions`, json("POST", body));

export const archiveDataset = (datasetId: string) => apiFetch<Dataset>(`${datasetPath(datasetId)}/archive`, { method: "POST" });
