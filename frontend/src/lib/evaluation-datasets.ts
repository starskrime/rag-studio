import { apiFetch, toQuery } from "@/lib/api";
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

export const evalKeys = {
  list: (params: { includeArchived: boolean; offset: number }) => ["evaluation-datasets", params] as const,
  all: ["evaluation-datasets"] as const,
};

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
