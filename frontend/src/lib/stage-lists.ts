import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { withParams } from "@/lib/explorer";
import { apiFetch, toQuery } from "@/lib/api";

export const MODALITIES = ["all", "text", "image", "table", "formula"] as const;
export type Modality = (typeof MODALITIES)[number];
export const PAGE_SIZE = 50;

export type ElementItem = {
  element_id: string;
  category: string;
  text: string;
  text_truncated: boolean;
  page_number: number | null;
};
export type ChunkItem = {
  chunk_id: string;
  ordinal: number;
  section: string;
  pages: number[];
  modalities: string[] | null;
  summarization_status: string | null;
  skipped_reason: string | null;
  preview: string;
};
type Page<T> = { items: T[]; total: number };

/** Which list a stage shows: partition lists elements, summarize its search representations, upload has none, the rest list chunks. */
export function listSource(stage: string, modality: Modality) {
  const kind = stage === "upload" ? "upload" : stage === "partition" ? "elements" : stage === "summarize" ? "representations" : "chunks";
  const params = kind === "elements" || kind === "chunks" ? { modality: modality === "all" ? undefined : modality } : {};
  return { kind, params } as const;
}

export const getElements = (runId: string, params: { modality?: string; offset: number }) =>
  apiFetch<Page<ElementItem>>(`/pipeline-runs/${encodeURIComponent(runId)}/elements?${toQuery({ ...params, limit: PAGE_SIZE })}`);
export const getRunChunks = (runId: string, params: { modality?: string; offset: number }) =>
  apiFetch<Page<ChunkItem>>(`/pipeline-runs/${encodeURIComponent(runId)}/chunks?${toQuery({ ...params, limit: PAGE_SIZE })}`);
export const getElement = (runId: string, elementId: string) =>
  apiFetch<ElementDetail>(`/pipeline-runs/${encodeURIComponent(runId)}/elements/${encodeURIComponent(elementId)}`);

export type ElementDetail = ElementItem & {
  text_as_html: string | null;
  bbox_frac: number[] | null;
  char_offset: number[] | null;
  modality: Record<"text" | "image" | "table" | "formula", boolean>;
  uncertain: boolean;
  uncertain_reasons: string[];
  assets: { artifact_id: string; kind: string; url: string }[];
  raw: unknown;
};

/** The badge text of a summarization outcome; null when the chunk has none (stage not reached). */
export function skipLabel(item: { status: string | null; skip_reason: string | null }) {
  if (item.status === "completed") return "AI processed";
  if (item.status === "failed") return "Failed";
  if (item.status !== "skipped") return null;
  return item.skip_reason === "text_only" ? "Skipped (text-only)" : (item.skip_reason ?? "Skipped").replaceAll("_", " ");
}

/** Reads and patches the explorer's URL params (`stage`, `modality`, `item`, `status`) without touching the others. */
export function useUrlParams() {
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams().toString();
  const params = new URLSearchParams(search);
  return {
    get: (key: string) => params.get(key),
    set: (patch: Record<string, string | undefined>, defaults?: Record<string, string>) => router.replace(`${pathname}?${withParams(search, patch, defaults)}`),
  };
}
