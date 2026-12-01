"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { Pager } from "@/components/pager";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge, type Status } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { listDocuments, type DocPage } from "@/lib/documents";
import { listVariants, type VariantPage } from "@/lib/index-variants";
import { hrefWithKb } from "@/lib/nav";
import { useUrlParams } from "@/lib/stage-lists";
import { MODALITY_FILTERS, REPRESENTATIONS, listVectors, type VectorPage } from "@/lib/vectors";
import { RecordInspector } from "./record-inspector";
import { RecordsTable } from "./records-table";

const PAGE_SIZE = 25;
const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";
const FIELD = ["variant", "modality", "document", "page", "representation"] as const;
// Variant status to the shared badge: the vector store lists a building variant as running.
const BADGE: Record<string, Status> = { ready: "completed", building: "running", failed: "failed", purged: "cancelled" };

export function VectorExplorer() {
  const { kbId } = useSelectedKb();
  const url = useUrlParams();
  const [variantParam, modality, document, page, representation, record] = [...FIELD, "record"].map((k) => url.get(k) ?? "");
  const offset = Number(url.get("offset") ?? 0) || 0;
  const filters = { modality, document_id: document, page, representation_type: representation };

  const variants = useQuery<VariantPage, ApiError>({ queryKey: ["index-variants", kbId, "picker"], queryFn: () => listVariants(kbId as string, { limit: 50 }), enabled: !!kbId });
  const documents = useQuery<DocPage, ApiError>({ queryKey: ["documents", kbId, "filter"], queryFn: () => listDocuments(kbId as string, { limit: 200 }), enabled: !!kbId });
  const list = useQuery<VectorPage, ApiError>({
    queryKey: ["vectors", kbId, variantParam, filters, offset],
    queryFn: () => listVectors(kbId as string, { ...filters, variant_id: variantParam || undefined, limit: PAGE_SIZE, offset }),
    enabled: !!kbId,
    placeholderData: (previous) => previous,
  });

  // Any filter change returns to the first page and closes the open record.
  const setFilter = (patch: Record<string, string>) => url.set({ ...patch, offset: undefined, record: undefined });
  const variant = list.data?.variant ?? null;
  const filenames = new Map((documents.data?.items ?? []).map((d) => [d.id, d.filename]));

  const status = list.isPending ? "Loading vector records" : list.data ? `${list.data.items.length} records shown` : "";
  const header = <PageHeader trail={[{ label: "Vector Explorer" }]} title="Vector Explorer" subtitle={variant?.collection_name ?? "Browse the vectors stored for a knowledge base"} />;

  let body;
  if (!kbId) {
    body = <EmptyState title="No knowledge base selected" description="Pick a knowledge base in the selector to browse its vectors." action={<Link className="text-brand underline" href="/knowledge-bases">Manage knowledge bases</Link>} />;
  } else if (list.error?.status === 410) {
    body = <EmptyState title="This index variant was purged" description="Its vectors are gone. Pick another variant or run the pipeline again." />;
  } else if (list.error) {
    body = <ErrorState error={list.error} onRetry={() => void list.refetch()} />;
  } else if (!list.data) {
    body = <Skeleton aria-busy="true" className="h-64" />;
  } else if (!variant) {
    body = <EmptyState title="No index variant yet" description="Vectors appear once a pipeline run reaches the index stage." action={<Link className="text-brand underline" href={hrefWithKb("/pipeline", kbId)}>Open the pipeline</Link>} />;
  } else {
    const { items, total, has_more } = list.data;
    body = (
      <>
        {variant.status !== "ready" && (
          <p role="status" className="rounded-lg border border-brand bg-running-bg px-3 py-2 text-code-key">
            {variant.status === "building" ? "This variant is still building: browsable but not chat-eligible." : "This variant failed to build: its records are browsable but not chat-eligible."}
          </p>
        )}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <div className="min-w-0 [&_.text-metric]:break-all [&_.text-metric]:text-body"><MetricCard label="Collection" value={variant.collection_name} /></div>
          <MetricCard label="Records" value={variant.record_count} />
          <MetricCard label="Dimensions" value={variant.dimensions} />
          <MetricCard label="Metric" value={variant.distance_metric} />
          <MetricCard label="Model" value={variant.embedding_model} />
          <div className="rounded-lg border border-line bg-card px-3 py-2.5">
            <p className="text-meta text-fg-muted">Status</p>
            <div className="mt-1"><StatusBadge status={BADGE[variant.status]} label={variant.status} /></div>
          </div>
        </div>
        <details className="rounded-lg border border-line bg-panel px-3 py-2">
          <summary className="cursor-pointer">Collection configuration</summary>
          <div className="pt-2"><JsonViewer value={variant.configuration} /></div>
        </details>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Modality
            <select className={SELECT} value={modality} onChange={(e) => setFilter({ modality: e.target.value })}>
              <option value="">All</option>
              {MODALITY_FILTERS.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Document
            <select className={SELECT} value={document} onChange={(e) => setFilter({ document: e.target.value })}>
              <option value="">All</option>
              {(documents.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Page
            <input type="number" min={1} className={`${SELECT} w-24`} value={page} onChange={(e) => setFilter({ page: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Representation
            <select className={SELECT} value={representation} onChange={(e) => setFilter({ representation: e.target.value })}>
              <option value="">All</option>
              {REPRESENTATIONS.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
        </div>
        <SplitPane
          tabLabels={["Records", "Inspector"]}
          showRight={!!record}
          leftSize={60}
          left={
            <div className="flex min-w-0 flex-col gap-3">
              <h2 className="text-body font-bold text-fg">Records</h2>
              {items.length === 0 ? (
                <EmptyState title="No records match" description="Clear a filter, or check the index variants if the collection is empty." action={<Link className="text-brand underline" href={hrefWithKb("/pipeline", kbId)}>Open the pipeline</Link>} />
              ) : (
                <RecordsTable items={items} filenames={filenames} selected={record || null} onSelect={(id) => url.set({ record: id })} />
              )}
              <Pager offset={offset} shown={items.length} total={total} hasMore={has_more} pageSize={PAGE_SIZE} onChange={(next) => url.set({ offset: String(next), record: undefined })} />
            </div>
          }
          right={<RecordInspector kb={kbId} id={record || null} variant={variant} />}
        />
      </>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {header}
      <StatusAnnouncer message={status} />
      {kbId && (variants.data?.items.length ?? 0) > 0 && (
        <label className="flex w-fit flex-col gap-1 text-meta text-fg-muted">
          Index variant
          <select className={SELECT} value={variantParam || variant?.id || ""} onChange={(e) => setFilter({ variant: e.target.value })}>
            {variants.data?.items.map((v) => <option key={v.id} value={v.id}>{`Revision ${v.revision} - ${v.status} - ${v.embedding_model}`}</option>)}
          </select>
        </label>
      )}
      {body}
    </div>
  );
}
