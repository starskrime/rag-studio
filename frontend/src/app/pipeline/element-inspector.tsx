"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { EvidenceView } from "@/components/evidence-view";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { TableHtml } from "@/components/table-html";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { getChunk, type ChunkDetail, type PdfBox } from "@/lib/explorer";
import { getElement, type ElementDetail } from "@/lib/stage-lists";
import { OutcomeBadge } from "./stage-outputs";

const COLLAPSED_CHARS = 1200;

/** Partition item: the enriched element (text as a text node, table through TableHtml, crops as images) and its raw JSON. */
export function ElementInspector({ runId, elementId }: { runId: string; elementId: string }) {
  const query = useQuery<ElementDetail, ApiError>({ queryKey: ["element", runId, elementId], queryFn: () => getElement(runId, elementId) });
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return <Skeleton aria-busy="true" className="h-40" />;
  const e = query.data;
  return (
    <div className="flex flex-col gap-3">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-fg-2">
        <dt className="text-fg-muted">Category</dt>
        <dd>{e.category}</dd>
        <dt className="text-fg-muted">Page</dt>
        <dd>{e.page_number ?? "unavailable"}</dd>
        <dt className="text-fg-muted">Element ID</dt>
        <dd className="break-all font-mono text-meta">{e.element_id}</dd>
        <dt className="text-fg-muted">Box (page fractions)</dt>
        <dd className="font-mono text-meta">{e.bbox_frac ? e.bbox_frac.map((v) => v.toFixed(3)).join(", ") : "unavailable"}</dd>
      </dl>
      {e.uncertain && (
        <p className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="border-warning text-warning">
            Uncertain
          </Badge>
          <span className="text-meta text-fg-2">{e.uncertain_reasons.join(", ")}</span>
        </p>
      )}
      {e.assets.map((asset) => (
        // eslint-disable-next-line @next/next/no-img-element -- artifact URL served by the API, size unknown
        <img key={asset.artifact_id} src={asset.url} alt={`${e.category} crop on page ${e.page_number ?? "?"}`} className="max-h-64 w-fit max-w-full rounded-md border border-line bg-white object-contain" />
      ))}
      {e.text_as_html && e.modality.table ? <TableHtml html={e.text_as_html} /> : <p className="whitespace-pre-wrap break-words text-fg-2">{e.text}</p>}
      <JsonViewer value={e.raw} />
    </div>
  );
}

/** Chunk-stage item: original text (collapsed when long), modalities, pages, summarization outcome and the link to the full Chunk Inspector. */
export function ChunkPanel({ runId, chunkId }: { runId: string; chunkId: string }) {
  const [expanded, setExpanded] = useState(false);
  const query = useQuery<ChunkDetail, ApiError>({ queryKey: ["chunk", chunkId], queryFn: () => getChunk(chunkId) });
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return <Skeleton aria-busy="true" className="h-40" />;
  const { original, search, modalities, pages } = query.data;
  const long = original.text.length > COLLAPSED_CHARS;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2 text-meta text-fg-2">
        <span>Modalities: {modalities?.join(", ") || "unavailable"}</span>
        <span>Pages: {pages.join(", ") || "unavailable"}</span>
        {search && <OutcomeBadge status={search.status} reason={search.skipped_reason} />}
      </div>
      <p className="whitespace-pre-wrap break-words text-fg-2">{expanded || !long ? original.text : `${original.text.slice(0, COLLAPSED_CHARS)}...`}</p>
      {long && (
        <Button variant="outline" size="sm" className="w-fit max-md:h-10" onClick={() => setExpanded(!expanded)}>
          {expanded ? "Collapse" : "Expand"}
        </Button>
      )}
      <Link className="w-fit text-brand underline" href={`/chunks/${encodeURIComponent(chunkId)}?run=${encodeURIComponent(runId)}`}>
        Open Chunk Inspector
      </Link>
    </div>
  );
}

/** The original document under the explorer: the selected element's page and box, or all source boxes of the selected chunk. */
export function EvidencePane({ runId, documentId, kind, itemId }: { runId: string; documentId: string; kind: string; itemId: string | null }) {
  const element = useQuery<ElementDetail, ApiError>({ queryKey: ["element", runId, itemId], queryFn: () => getElement(runId, itemId as string), enabled: kind === "elements" && !!itemId });
  const chunk = useQuery<ChunkDetail, ApiError>({ queryKey: ["chunk", itemId], queryFn: () => getChunk(itemId as string), enabled: kind !== "elements" && kind !== "upload" && !!itemId });
  const sources = element.data
    ? [{ element_id: element.data.element_id, page: element.data.page_number ?? 1, bbox_frac: element.data.bbox_frac, category: element.data.category }]
    : (chunk.data?.provenance.source_elements ?? []);
  const boxes: PdfBox[] = sources.flatMap((e) => (e.bbox_frac ? [{ id: e.element_id, page: e.page, frac: e.bbox_frac, label: e.category, selected: !!element.data }] : []));
  const offset = element.data?.char_offset;
  return (
    <EvidenceView
      key={itemId}
      documentId={documentId}
      page={sources[0]?.page}
      boxes={boxes}
      boxesUnavailable={sources.some((e) => !e.bbox_frac)}
      caption={element.data && `${offset ? `Characters ${offset[0]}-${offset[1]}\n` : ""}${element.data.text}`}
    />
  );
}
