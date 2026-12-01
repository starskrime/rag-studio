"use client";

import { useQuery } from "@tanstack/react-query";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { Pager } from "@/components/pager";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { getChunk, type ChunkDetail } from "@/lib/explorer";
import { getSearchRepresentations, type RepresentationItem, type RepresentationPage } from "@/lib/search-representations";
import { PAGE_SIZE, skipLabel, useUrlParams } from "@/lib/stage-lists";
import { useState } from "react";
import { OutcomeBadge, OutputRow } from "./stage-outputs";

const STATUSES: RepresentationItem["status"][] = ["completed", "skipped", "failed"];

/** Real counts, status chips and the item list of the summarize stage (a failed stage stores no counts on its row, so they come from the API). */
export function SummarizeList({ runId, running }: { runId: string; running: boolean }) {
  const url = useUrlParams();
  const status = STATUSES.find((s) => s === url.get("status"));
  const [offset, setOffset] = useState(0);
  const query = useQuery<RepresentationPage, ApiError>({
    queryKey: ["search-representations", runId, status, offset],
    queryFn: () => getSearchRepresentations(runId, status, offset),
    refetchInterval: running ? 2000 : false,
  });
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return <Skeleton aria-busy="true" className="h-40" />;
  const { counts, items, total } = query.data;
  const metrics: [string, string | number][] = [
    ["Skipped (text only)", counts.skipped_text_only],
    ["AI processed", counts.ai_completed],
    ["Cache hits", counts.cache_hits],
    ["Failed", counts.failed],
    ["Input tokens", counts.input_tokens],
    ["Output tokens", counts.output_tokens],
    ["Cost", counts.cost === null ? "Cost unavailable" : `$${counts.cost.toFixed(4)}`],
  ];
  const chips: [string, RepresentationItem["status"] | undefined, number][] = [
    ["All", undefined, counts.total],
    ["AI processed", "completed", counts.ai_completed],
    ["Skipped", "skipped", counts.skipped_text_only + counts.skipped_empty + counts.skipped_diagnostic],
    ["Failed", "failed", counts.failed],
  ];
  const choose = (next: string | undefined) => {
    setOffset(0);
    url.set({ status: next, item: undefined });
  };
  return (
    <div className="flex flex-col gap-3">
      <div aria-live="polite" className="grid grid-cols-2 gap-3">
        {metrics.map(([label, value]) => (
          <MetricCard key={label} label={label} value={value} />
        ))}
      </div>
      <div role="group" aria-label="Summarization filter" className="flex flex-wrap gap-2">
        {chips.map(([label, value, count]) => (
          <button
            key={label}
            type="button"
            aria-pressed={value === status}
            onClick={() => choose(value)}
            className={`h-8 rounded-full border px-3 text-meta max-md:h-10 ${value === status ? "border-brand bg-running-bg text-fg" : "border-line text-fg-2"}`}
          >
            {label} ({count})
          </button>
        ))}
      </div>
      {items.length === 0 ? (
        <EmptyState title="No chunks in this filter" description="Pick another status to see the chunks the summarize stage handled." />
      ) : (
        <>
          <ul className="flex flex-col gap-1.5">
            {items.map((item) => (
              <OutputRow
                key={item.chunk_id}
                label={`Chunk ${item.ordinal}`}
                text={item.search_excerpt ?? item.original_excerpt}
                badge={<OutcomeBadge status={item.status} reason={item.skip_reason} />}
                selected={item.chunk_id === url.get("item")}
                onSelect={() => url.set({ item: item.chunk_id })}
              />
            ))}
          </ul>
          <Pager offset={offset} shown={items.length} total={total} pageSize={PAGE_SIZE} onChange={setOffset} />
        </>
      )}
    </div>
  );
}

/** The selected chunk: original beside generated search text, real usage, and the error with Retry when it failed. No AI call from the UI. */
export function SummarizeInspector({ chunkId, onRetry, retrying }: { chunkId: string; onRetry: () => void; retrying: boolean }) {
  const query = useQuery<ChunkDetail, ApiError>({ queryKey: ["chunk", chunkId], queryFn: () => getChunk(chunkId) });
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data) return <Skeleton aria-busy="true" className="h-40" />;
  const { original, search, ai } = query.data;
  const label = skipLabel({ status: search?.status ?? null, skip_reason: search?.skipped_reason ?? null });
  const usage = ai?.usage as { input_tokens?: number; output_tokens?: number } | null | undefined;
  const error = typeof ai?.error === "string" ? ai.error : ai?.error?.message;
  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 md:grid-cols-2">
        <section className="flex flex-col gap-1 rounded-md border border-line p-3">
          <h3 className="text-meta font-medium text-fg-muted">Original</h3>
          <p className="whitespace-pre-wrap break-words text-fg-2">{original.text}</p>
        </section>
        <section className="flex flex-col gap-1 rounded-md border border-line p-3">
          <h3 className="text-meta font-medium text-fg-muted">Generated search text</h3>
          <p className="whitespace-pre-wrap break-words text-fg-2">{search?.search_text ?? label ?? "Not generated yet"}</p>
        </section>
      </div>
      {error && (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-error">
            {error}
          </p>
          <Button size="sm" className="max-md:h-10" disabled={retrying} onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
      {ai && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-fg-2">
          <dt className="text-fg-muted">Tokens</dt>
          <dd>{usage ? `${usage.input_tokens ?? "unavailable"} in, ${usage.output_tokens ?? "unavailable"} out` : "unavailable"}</dd>
          <dt className="text-fg-muted">Duration</dt>
          <dd>{ai.duration_ms === null ? "unavailable" : `${ai.duration_ms} ms`}</dd>
          <dt className="text-fg-muted">Cost</dt>
          <dd>{ai.cost === null ? "unavailable" : `${ai.cost} ${ai.currency ?? ""}`.trim()}</dd>
          <dt className="text-fg-muted">Cache hit</dt>
          <dd>{ai.cache_hit === null ? "unavailable" : ai.cache_hit ? "Yes" : "No"}</dd>
        </dl>
      )}
    </div>
  );
}
