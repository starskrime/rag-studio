import { Button } from "@/components/ui/button";
import type { Unavailable } from "@/lib/explorer";

const reasons: Record<string, string> = {
  no_ready_variant: "No ready index variant contains this chunk yet. Run the pipeline to the index stage.",
  chunk_not_indexed: "This chunk was not indexed in the selected variant.",
  variant_purged: "The selected index variant was purged, so its vectors are gone.",
  variant_failed: "The selected index variant failed to build.",
  chroma_unreachable: "ChromaDB did not answer. Check that the chroma service is running, then retry.",
  record_missing: "ChromaDB is reachable but has no record for this chunk.",
};

export const isUnavailable = (section: unknown): section is Unavailable => (section as Unavailable).available === false;

/** An unavailable section keeps the rest of the page usable and says what to do next. */
export function UnavailablePanel({ reason, onRetry }: { reason: string; onRetry: () => void }) {
  return (
    <div role="status" className="flex flex-col items-start gap-2 rounded-lg border border-warning/40 bg-card p-4">
      <p className="font-semibold">Not available</p>
      <p className="text-fg-2">{reasons[reason] ?? reason}</p>
      <Button variant="outline" size="sm" className="max-md:h-10" onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}
