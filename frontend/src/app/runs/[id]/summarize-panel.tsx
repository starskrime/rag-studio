"use client";

import { useQuery } from "@tanstack/react-query";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { getSearchRepresentations, type RepresentationPage } from "@/lib/search-representations";

const POLL_MS = 2000;

/** Real counts and the failed chunks of the summarize stage, read from the API (a failed stage stores no counts on its row). */
export function SummarizePanel({ runId, running }: { runId: string; running: boolean }) {
  const query = useQuery<RepresentationPage, ApiError>({
    queryKey: ["search-representations", runId, "failed", running],
    queryFn: () => getSearchRepresentations(runId, "failed"),
    refetchInterval: running ? POLL_MS : false,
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
  return (
    <div className="flex flex-col gap-3">
      <div aria-live="polite" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {metrics.map(([label, value]) => (
          <MetricCard key={label} label={label} value={value} />
        ))}
      </div>
      <h3 className="text-meta font-medium text-fg-muted">
        Failed chunks{total > items.length ? ` (showing ${items.length} of ${total})` : ""}
      </h3>
      {items.length === 0 ? (
        <EmptyState title="No failed chunks" description="Every chunk that needed a model call has a search text." />
      ) : (
        <ul className="flex flex-col divide-y divide-line rounded-md border border-line">
          {items.map((item) => (
            <li key={item.chunk_id} className="flex flex-col gap-1 px-3 py-2">
              <span>
                Chunk {item.ordinal} · attempt {item.attempt} · <code className="font-mono">{item.error?.code}</code>
              </span>
              <span className="text-meta break-words text-fg-2">{item.error?.message}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
