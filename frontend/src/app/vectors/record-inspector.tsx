"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { EvidenceView } from "@/components/evidence-view";
import { JsonViewer } from "@/components/json-viewer";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { getChunk, type ChunkDetail } from "@/lib/explorer";
import { getVectorRecord, distanceLabel, type VectorRecord, type VectorVariant } from "@/lib/vectors";

const TEXT_LIMIT = 600;
const WELL = "max-h-48 overflow-auto rounded-sm bg-canvas p-3 font-mono text-meta text-fg-2";

function Source({ chunkId, variantId }: { chunkId: string; variantId: string }) {
  const chunk = useQuery<ChunkDetail, ApiError>({ queryKey: ["chunk", chunkId, variantId], queryFn: () => getChunk(chunkId, { variantId }) });
  if (chunk.error) return <ErrorState error={chunk.error} onRetry={() => void chunk.refetch()} />;
  if (!chunk.data) return <Skeleton aria-busy="true" className="h-64" />;
  const sources = chunk.data.provenance.source_elements;
  return (
    <EvidenceView
      key={chunkId}
      documentId={chunk.data.document_id}
      page={sources[0]?.page}
      boxes={sources.flatMap((e) => (e.bbox_frac ? [{ id: e.element_id, page: e.page, frac: e.bbox_frac, label: e.category }] : []))}
      boxesUnavailable={sources.some((e) => !e.bbox_frac)}
      caption={chunk.data.original.text}
    />
  );
}

function Payload({ record }: { record: VectorRecord }) {
  const [full, setFull] = useState(false);
  const long = record.document.length > TEXT_LIMIT;
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h3 className="mb-1 text-meta font-semibold text-fg-muted">Indexed text</h3>
        <p className="whitespace-pre-wrap break-words text-fg-2">{full || !long ? record.document : `${record.document.slice(0, TEXT_LIMIT)}...`}</p>
        {long && (
          <Button variant="link" size="sm" className="px-0 max-md:h-10" onClick={() => setFull(!full)}>
            {full ? "Show less" : "Show all"}
          </Button>
        )}
      </div>
      <div>
        <h3 className="mb-1 text-meta font-semibold text-fg-muted">Metadata</h3>
        <JsonViewer value={record.metadata} />
      </div>
    </div>
  );
}

/** The right pane: one stored record read from Chroma, in tabs so the panel stays short. */
export function RecordInspector({ kb, id, variant, ranked }: { kb: string; id: string | null; variant: VectorVariant; ranked?: { metric: string; distances: Map<string, number> } }) {
  const record = useQuery<VectorRecord, ApiError>({
    queryKey: ["vector-record", kb, variant.id, id],
    queryFn: () => getVectorRecord(kb, id as string, variant.id),
    enabled: !!id,
  });
  if (!id) return <EmptyState title="No record selected" description="Select a row to inspect its vector, payload and source." />;
  if (record.error) return <ErrorState error={record.error} onRetry={() => void record.refetch()} />;
  if (!record.data) return <Skeleton aria-busy="true" className="h-64" />;
  const r = record.data;
  const { ingestion_snapshot_id: snapshot, run_id: run, ...lineage } = r.lineage;
  return (
    <section aria-label="Record inspector" className="flex min-w-0 flex-col gap-2">
      <h2 className="text-body font-bold text-fg">Record</h2>
      <Tabs defaultValue="overview" key={r.id}>
        <TabsList className="h-auto w-full flex-wrap">
          {["overview", "vector", "payload", "lineage", "source"].map((t) => (
            <TabsTrigger key={t} value={t} className="capitalize">{t}</TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="overview" className="pt-3">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-fg-muted">Vector id</dt><dd className="break-all font-mono">{r.id}</dd>
            <dt className="text-fg-muted">Dimensions</dt><dd>{r.vector.length}</dd>
            <dt className="text-fg-muted">Vector norm</dt><dd className="font-mono">{r.vector_norm.toFixed(6)}</dd>
            <dt className="text-fg-muted">Collection</dt><dd className="break-all font-mono">{variant.collection_name}</dd>
            {ranked?.distances.has(r.id) && (
              <><dt className="text-fg-muted">{distanceLabel(ranked.metric)}</dt><dd className="font-mono text-fg-2">{ranked.distances.get(r.id)}</dd></>
            )}
            <dt className="text-fg-muted">Chunk</dt>
            <dd><Link className="text-brand underline" href={`${r.chunk_url}?variant=${encodeURIComponent(variant.id)}`}>Open chunk</Link></dd>
          </dl>
        </TabsContent>
        <TabsContent value="vector" className="pt-3">
          <p className="mb-1 text-meta text-fg-muted">{r.vector.length} raw values, stored in Chroma.</p>
          <pre tabIndex={0} aria-label="Raw vector values" className={WELL}>{r.vector.map((v, i) => `${i}: ${v}`).join("\n")}</pre>
        </TabsContent>
        <TabsContent value="payload" className="pt-3"><Payload record={r} /></TabsContent>
        <TabsContent value="lineage" className="pt-3">
          <div className="flex flex-col gap-3">
            <JsonViewer value={lineage} />
            <p className="text-meta text-fg-muted">
              Run <Link className="text-brand underline" href={`/pipeline?run=${encodeURIComponent(run)}`}>{run}</Link>, snapshot <code className="font-mono">{snapshot}</code>
            </p>
          </div>
        </TabsContent>
        <TabsContent value="source" className="pt-3"><Source chunkId={r.chunk_id} variantId={variant.id} /></TabsContent>
      </Tabs>
    </section>
  );
}
