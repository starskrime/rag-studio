"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { EvidenceView } from "@/components/evidence-view";
import { JsonViewer } from "@/components/json-viewer";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { TableHtml } from "@/components/table-html";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { CHUNK_TABS, getChunk, tabFromParam, withParams, type ChunkDetail } from "@/lib/explorer";
import { AiInputTab, AiOutputTab } from "./ai-tabs";
import { EmbeddingTab } from "./embedding-tab";
import { isUnavailable, UnavailablePanel } from "./unavailable";

const labels = { original: "Original", "search-text": "Search Text", "ai-input": "AI Input", "ai-output": "AI Output", langchain: "LangChain Document", embedding: "Embedding", chroma: "ChromaDB Payload", provenance: "Provenance" };

const Text = ({ text }: { text: string }) => (
  <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-canvas p-3 font-body text-body">{text}</pre>
);

function OriginalContent({ chunk }: { chunk: ChunkDetail }) {
  const { text, table_html, assets } = chunk.original;
  return (
    <div className="flex flex-col gap-3">
      {assets.map((a) => (
        // eslint-disable-next-line @next/next/no-img-element -- served by the API, not an optimizable static asset
        <img key={a.asset_id} src={a.url} alt={`${a.kind} on page ${a.page}`} className="max-h-80 w-fit max-w-full rounded border border-line" />
      ))}
      {table_html && <TableHtml html={table_html} />}
      {text && <Text text={text} />}
    </div>
  );
}

function SearchText({ chunk }: { chunk: ChunkDetail }) {
  const { search } = chunk;
  if (!search) return <EmptyState title="No search text yet" description="The summarize stage has not produced a representation for this chunk." />;
  return (
    <div className="flex flex-col gap-3">
      <Badge variant="outline" className={search.skipped ? "border-success-line bg-success-bg text-success" : "border-line"}>
        {search.skipped ? "Original text used (no AI call)" : `AI generated (${search.representation_type})`}
      </Badge>
      {search.search_text !== null && <Text text={search.search_text} />}
    </div>
  );
}

function Sources({ chunk }: { chunk: ChunkDetail }) {
  return (
    <section aria-label="Source elements">
      <h2 className="mb-2 text-body font-semibold">Source elements</h2>
      <ul className="flex flex-col gap-1">
        {chunk.provenance.source_elements.map((e) => (
          <li key={e.element_id} className="flex justify-between gap-2 rounded border border-line px-2 py-1 text-meta">
            <span className="font-mono text-cyan">{e.category}</span>
            <span className="text-fg-muted">page {e.page}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ChunkInspector({ id }: { id: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = tabFromParam(params.get("tab"));
  const variant = params.get("variant") ?? undefined;
  const run = params.get("run");
  const { data: chunk, error, refetch } = useQuery<ChunkDetail, ApiError>({ queryKey: ["chunk", id, variant], queryFn: () => getChunk(id, { variantId: variant }) });

  if (error) return <ErrorState error={{ message: error.message, correlationId: error.correlationId }} onRetry={() => void refetch()} />;
  if (!chunk) return <Skeleton aria-busy="true" className="h-96" />;

  const retry = () => void refetch();
  const multimodal = chunk.modalities?.some((m) => m !== "text") ?? false;
  const runId = run ?? chunk.run_id;
  const original = <OriginalContent chunk={chunk} />;
  const sources = chunk.provenance.source_elements;
  const body: Record<(typeof CHUNK_TABS)[number], React.ReactNode> = {
    original: multimodal && chunk.search ? (
      <div className="grid gap-4 md:grid-cols-2">
        <div><h3 className="mb-1 text-meta font-semibold text-fg-muted">Original</h3>{original}</div>
        <div><h3 className="mb-1 text-meta font-semibold text-fg-muted">Search Text</h3><SearchText chunk={chunk} /></div>
      </div>
    ) : original,
    "search-text": <SearchText chunk={chunk} />,
    "ai-input": <AiInputTab chunk={chunk} />,
    "ai-output": <AiOutputTab chunk={chunk} />,
    langchain: chunk.langchain_document ? <JsonViewer value={chunk.langchain_document} /> : <EmptyState title="No LangChain document yet" description="It is built once the chunk has search text." />,
    embedding: <EmbeddingTab chunk={chunk} variantId={variant} onRetry={retry} />,
    chroma: isUnavailable(chunk.chroma) ? <UnavailablePanel reason={chunk.chroma.reason} onRetry={retry} /> : <JsonViewer value={chunk.chroma} />,
    provenance: (
      <div className="flex flex-col gap-3">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-fg-muted">Association</dt><dd>{chunk.provenance.association_method || "none"}</dd>
          <dt className="text-fg-muted">Code revision</dt><dd className="font-mono">{chunk.provenance.code_revision ?? "unknown"}</dd>
          <dt className="text-fg-muted">Content hash</dt><dd className="break-all font-mono">{chunk.original.content_hash}</dd>
          <dt className="text-fg-muted">Snapshot</dt>
          <dd><Link className="text-brand underline" href={`/pipeline?run=${encodeURIComponent(runId)}`}>{chunk.provenance.snapshot_id}</Link></dd>
        </dl>
        <JsonViewer value={chunk.provenance.pipeline_version} />
      </div>
    ),
  };

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Pipeline", href: `/pipeline?run=${encodeURIComponent(runId)}` }, { label: "Chunk" }]}
        title={chunk.section_path.join(" > ") || "Chunk"}
        subtitle={`Pages ${chunk.pages.join(", ")} · ${(chunk.modalities ?? []).join(", ")}`}
      />
      <SplitPane
        tabLabels={["Source", "Details"]}
        showRight
        left={
          <div className="flex flex-col gap-4">
            <EvidenceView
              documentId={chunk.document_id}
              page={sources[0]?.page}
              boxes={sources.flatMap((e) => (e.bbox_frac ? [{ id: e.element_id, page: e.page, frac: e.bbox_frac, label: e.category }] : []))}
              boxesUnavailable={sources.some((e) => !e.bbox_frac)}
              caption={chunk.original.text}
            />
            {chunk.original.assets.length > 0 && original}
            <Sources chunk={chunk} />
          </div>
        }
        right={
          <Tabs value={tab} onValueChange={(value) => router.replace(`${pathname}?${withParams(params.toString(), { tab: value }, { tab: "original" })}`)}>
            <TabsList className="max-w-full overflow-x-auto">
              {CHUNK_TABS.map((t) => (
                <TabsTrigger key={t} value={t}>{labels[t]}</TabsTrigger>
              ))}
            </TabsList>
            {CHUNK_TABS.map((t) => (
              <TabsContent key={t} value={t} className="pt-3">{body[t]}</TabsContent>
            ))}
          </Tabs>
        }
      />
    </div>
  );
}
