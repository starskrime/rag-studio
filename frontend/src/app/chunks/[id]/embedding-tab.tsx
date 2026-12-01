import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import { getChunk, previewValues, type ChunkDetail } from "@/lib/explorer";
import { isUnavailable, UnavailablePanel } from "./unavailable";

export function EmbeddingTab({ chunk, variantId, onRetry }: { chunk: ChunkDetail; variantId?: string; onRetry: () => void }) {
  const [wantFull, setWantFull] = useState(false);
  const embedding = chunk.embedding;
  // The full vector is a separate request and is not cached: it is large and only wanted on demand.
  const full = useQuery<ChunkDetail, ApiError>({
    queryKey: ["chunk-vector", chunk.chunk_id, variantId],
    queryFn: () => getChunk(chunk.chunk_id, { variantId, includeVector: true }),
    enabled: wantFull,
    gcTime: 0,
  });
  if (isUnavailable(embedding)) return <UnavailablePanel reason={embedding.reason} onRetry={onRetry} />;
  const vector = full.data && !isUnavailable(full.data.embedding) ? full.data.embedding.vector : undefined;
  return (
    <div className="flex flex-col gap-3">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-fg-muted">Model</dt>
        <dd>{embedding.model}</dd>
        <dt className="text-fg-muted">Dimensions</dt>
        <dd>{embedding.dimensions}</dd>
        <dt className="text-fg-muted">Tokens</dt>
        <dd>{embedding.token_estimate ?? "n/a"} (estimated)</dd>
        <dt className="text-fg-muted">Norm</dt>
        <dd>{embedding.norm.toFixed(4)}</dd>
      </dl>
      <div>
        <h3 className="mb-1 text-meta font-semibold text-fg-muted">First {embedding.vector_preview.length} values</h3>
        <p className="break-words rounded-lg border border-line bg-canvas p-3 font-mono text-meta">{previewValues(embedding.vector_preview).join(", ")}</p>
      </div>
      {vector ? (
        <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-canvas p-3 font-mono text-meta">{vector.join(", ")}</pre>
      ) : (
        <Button variant="outline" size="sm" className="w-fit max-md:h-10" disabled={full.isFetching} onClick={() => setWantFull(true)}>
          {full.isFetching ? "Loading vector" : "Load full vector"}
        </Button>
      )}
      {full.error && <p role="alert" className="text-error">{full.error.message} (correlation ID {full.error.correlationId})</p>}
    </div>
  );
}
