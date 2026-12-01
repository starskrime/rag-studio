"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { useId } from "react";
import { ErrorState } from "@/components/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { binLabel, previewChunks, type ChunkPreviewResult, type ChunkRow } from "@/lib/chunk-preview";
import { sampleScope, type Sample } from "@/lib/partition-sample";
import type { LaunchInput } from "@/lib/runs";
import { Waiting } from "./sample-panel";
import { previewSrcDoc, sanitizeHtml } from "@/lib/sanitize-html";

const WIDTH = 300;
const HEIGHT = 80;

function Histogram({ distribution }: { distribution: ChunkPreviewResult["distribution"] }) {
  const { bins, unit } = distribution;
  const top = Math.max(...bins.map((bin) => bin.count), 1);
  const slot = WIDTH / bins.length;
  return (
    <div className="flex flex-col gap-2">
      <svg role="img" aria-label={`Chunk size histogram in ${unit}; the table below lists every bar`} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-20 w-full">
        {bins.map((bin, index) => {
          const height = (bin.count / top) * (HEIGHT - 4);
          return <rect key={index} x={index * slot + 1} y={HEIGHT - height} width={slot - 2} height={height} rx={2} className="fill-brand" />;
        })}
      </svg>
      <details>
        <summary className="cursor-pointer text-meta text-fg-2 focus-visible:outline-2 focus-visible:outline-ring">Histogram as a table</summary>
        <table className="mt-1 w-full text-meta">
          <caption className="sr-only">Chunks per size range in {unit}</caption>
          <thead>
            <tr className="text-left text-fg-2">
              <th scope="col" className="font-medium">Size ({unit})</th>
              <th scope="col" className="font-medium">Chunks</th>
            </tr>
          </thead>
          <tbody>
            {bins.map((bin, index) => (
              <tr key={index}>
                <td>{binLabel(bin)}</td>
                <td>{bin.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function ChunkItem({ chunk, unit }: { chunk: ChunkRow; unit: string }) {
  const size = chunk.tokens ?? chunk.chars;
  return (
    <li className="flex min-w-0 flex-col gap-1.5 rounded-lg bg-raised p-2.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-meta">
        <span className="font-mono text-code-key">#{chunk.ordinal}</span>
        <span className="text-fg-2">
          {chunk.pages.length ? `p. ${chunk.pages.join(", ")}` : "no page"} · {size} {unit}
        </span>
        {chunk.status === "skipped" && <Badge variant="outline">skipped: {chunk.skip_reason}</Badge>}
        {chunk.modalities.map((modality) => (
          <Badge key={modality} variant="secondary">{modality}</Badge>
        ))}
      </div>
      {chunk.section_path.length > 0 && <p className="text-meta text-fg-2 break-words">{chunk.section_path.join(" › ")}</p>}
      {chunk.table_html ? (
        <iframe sandbox="" title={`Table in chunk ${chunk.ordinal}`} srcDoc={previewSrcDoc(sanitizeHtml(chunk.table_html))} className="h-32 w-full rounded border border-line bg-white" />
      ) : (
        <p className="line-clamp-3 break-words text-fg-2">{chunk.preview || "Empty chunk"}</p>
      )}
      {chunk.association.map((note) => (
        <p key={note.element_id} className="text-meta text-fg-2 break-words">
          Visual <code className="font-mono">{note.element_id}</code>: {note.method.replaceAll("_", " ")}
        </p>
      ))}
    </li>
  );
}

/** Live chunk preview of a run's partition, or of the sample partition when no run matches, with the wizard's chunking settings; `ready` is false while the inputs are still being typed. */
export function ChunkPreview({ input, ready, sample, sampleError, onRetrySample }: { input: LaunchInput | null; ready: boolean; sample?: Sample; sampleError?: ApiError | null; onRetrySample: () => void }) {
  const heading = useId();
  const query = useInfiniteQuery<ChunkPreviewResult, ApiError>({
    queryKey: ["chunk-preview", JSON.stringify(input), sample?.status === "completed"],
    queryFn: ({ pageParam }) => previewChunks(input as LaunchInput, pageParam as number),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.limit < last.total ? last.offset + last.limit : undefined),
    enabled: !!input && ready,
    retry: false,
  });
  const first = query.data?.pages[0];
  const unit = first?.distribution.unit ?? "characters";
  const dropped = first?.dropped ?? 0;
  const error = query.error;

  let body;
  if (error?.code === "partition_required") {
    body = sampleError ? (
      <ErrorState error={sampleError} onRetry={onRetrySample} />
    ) : sample?.status === "failed" ? (
        <p role="alert" className="text-error">The sample partition failed, so there is nothing to chunk. Go back to Partitioning to read the error and retry.</p>
      ) : (
        <Waiting>Waiting for the sample partition of the first 2 pages. The preview appears when it finishes.</Waiting>
      );
  } else if (error?.status === 422) {
    body = <p role="alert" className="text-error">The chunking settings are invalid. Fix the fields marked in the form.</p>;
  } else if (error) {
    body = <ErrorState error={error} onRetry={() => void query.refetch()} />;
  } else if (!first || !ready) {
    body = <Skeleton aria-busy="true" className="h-48" />;
  } else {
    body = (
      <>
        {first.source.kind === "sample" && <p className="text-meta text-fg-2">Preview of a sample: {sampleScope(first.source)}. Chunk counts are for the sample, not the whole file.</p>}
        <p aria-live="polite" className="text-body">
          <strong className="text-metric font-bold">{first.chunk_count}</strong> chunks with {first.strategy}
          {first.skipped > 0 && `, ${first.skipped} skipped as empty`}
        </p>
        <Histogram distribution={first.distribution} />
        <div className="flex flex-wrap items-center gap-2 text-meta">
          {Object.entries(first.modality_counts).map(([modality, count]) => (
            <Badge key={modality} variant="secondary">{modality} {count}</Badge>
          ))}
          <span className={dropped > 0 ? "font-semibold text-error" : "text-fg-2"} role={dropped > 0 ? "alert" : undefined}>
            Visuals {first.visual_elements.total}: {first.visual_elements.associated} attached, {first.visual_elements.standalone} standalone, {dropped} dropped
          </span>
        </div>
        <ul className="flex flex-col gap-2">
          {query.data?.pages.flatMap((page) => page.chunks).map((chunk) => (
            <ChunkItem key={chunk.ordinal} chunk={chunk} unit={unit === "tokens" ? "tokens" : "chars"} />
          ))}
        </ul>
        {query.hasNextPage && (
          <Button variant="outline" size="sm" className="w-fit max-md:h-10" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
            {query.isFetchingNextPage ? "Loading" : "Show more"}
          </Button>
        )}
      </>
    );
  }
  return (
    <section aria-labelledby={heading} aria-busy={!ready || query.isFetching} className="flex min-w-0 flex-col gap-3 rounded-lg border border-line bg-panel p-3">
      <h2 id={heading} className="font-semibold">
        Chunk preview
      </h2>
      {body}
    </section>
  );
}
