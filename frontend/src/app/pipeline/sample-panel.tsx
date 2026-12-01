"use client";

import { Loader2 } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { Effective } from "@/lib/config";
import { sampleScope, type Sample } from "@/lib/partition-sample";

/** A spinner line with the real seconds since it appeared; it mounts when the wait starts. */
export function Waiting({ children }: { children: ReactNode }) {
  const [since] = useState(Date.now);
  const [now, setNow] = useState(since);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <p className="flex items-start gap-2">
      <Loader2 aria-hidden="true" className="mt-0.5 size-4 shrink-0 animate-spin text-brand motion-reduce:animate-none" />
      <span>
        {children} <span className="text-fg-2">({Math.floor((now - since) / 1000)} s)</span>
      </span>
    </p>
  );
}

type SampleState = { sample?: Sample; error: ApiError | null; restart: () => void };

/** The sample partition of the first pages with the step's settings: running, counts and element rows, or the failure. */
export function SamplePanel({ state, draft, hasFile, onUpload }: { state: SampleState; draft: Effective; hasFile: boolean; onUpload: () => void }) {
  const heading = useId();
  const { sample, error } = state;
  const partition = draft.partition as Record<string, string>;
  const how = partition.strategy === "hi_res" ? `hi_res (layout model ${partition.hi_res_model_name}, OCR)` : partition.strategy;
  const cropsImages = partition.strategy === "hi_res" && ((draft.partition as { extract_image_block_types?: string[] }).extract_image_block_types?.length ?? 0) > 0;
  const failure = sample?.status === "failed" ? { message: sample.error?.message ?? "The sample partition failed.", correlationId: sample.error?.correlation_id ?? "not recorded" } : error;

  let body: ReactNode;
  if (!hasFile) {
    body = <EmptyState title="Upload a file first" description="The sample partitions the first pages of your file." action={<Button size="sm" className="max-md:h-10" onClick={onUpload}>Go to Files</Button>} />;
  } else if (failure) {
    body = <ErrorState error={failure} onRetry={state.restart} />;
  } else if (!sample || sample.status === "running") {
    body = (
      <>
        <Waiting>Partitioning the first 2 pages (a file without pages is partitioned whole) with {how}.{partition.strategy === "hi_res" ? " The first run loads the layout model, this can take a while." : ""}</Waiting>
        <Skeleton aria-hidden="true" className="h-40" />
      </>
    );
  } else {
    body = (
      <>
        <p>
          <strong className="text-metric font-bold">{sample.counts?.elements ?? 0}</strong> elements from {sampleScope(sample)}. The full run partitions the whole file{cropsImages ? " and also crops images and tables" : ""}.
        </p>
        <ul aria-label="Elements by category" className="flex flex-wrap gap-2">
          {Object.entries(sample.counts?.by_category ?? {}).map(([category, count]) => (
            <li key={category} className="rounded-sm border border-line bg-card px-2 py-1 text-meta">
              <span className="font-mono text-code-key">{category}</span> {count}
            </li>
          ))}
        </ul>
        <ul aria-label="First elements" className="flex flex-col gap-1.5">
          {sample.elements.map((element, index) => (
            <li key={index} className="flex min-w-0 items-baseline gap-2 rounded-sm bg-raised px-2.5 py-1.5 text-meta">
              <span className="shrink-0 font-mono text-code-key">{element.category}</span>
              <span className="min-w-0 flex-1 truncate text-fg">{element.text}</span>
              {element.page != null && <span className="shrink-0 text-fg-2">p. {element.page}</span>}
            </li>
          ))}
        </ul>
        {sample.elements.length === 0 && <p className="text-fg-2">The sample produced no elements.</p>}
      </>
    );
  }
  return (
    <section aria-labelledby={heading} aria-busy={hasFile && (!sample || sample.status === "running")} className="flex min-w-0 flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <h2 id={heading} className="text-sm font-bold text-fg">Partition output</h2>
      {body}
      <StatusAnnouncer message={!hasFile || !sample ? "" : sample.status === "running" ? "Sample partition running" : sample.status === "completed" ? `Sample partition finished: ${sample.counts?.elements ?? 0} elements` : "Sample partition failed"} />
    </section>
  );
}
