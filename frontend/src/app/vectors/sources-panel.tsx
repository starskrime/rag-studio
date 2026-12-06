import Link from "next/link";
import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { hrefWithKb } from "@/lib/nav";
import { distanceLabel, pagesLabel, type EvidenceResponse } from "@/lib/vectors";

/** The sources an evidence search selected, one row per source (the "Partition output" card of the mockup). */
export function SourcesPanel({ kb, evidence, pending }: { kb: string; evidence?: EvidenceResponse; pending: boolean }) {
  if (pending) return <Skeleton aria-busy="true" className="h-40" />;
  if (!evidence) return <EmptyState title="No evidence search yet" description="Tick Resolve evidence and run a search to see the sources." />;
  const { sources, candidates, metric } = evidence;
  if (sources.length === 0)
    return (
      <EmptyState
        title="No source passed the threshold and budgets"
        description={`${candidates.length} candidates were found and none fit.`}
        action={<Link className="text-brand underline focus-visible:outline-2 focus-visible:outline-brand" href={hrefWithKb("/configuration", kb)}>Raise the budget in Pipeline Configuration</Link>}
      />
    );
  return (
    <section aria-label="Evidence sources" className="flex min-w-0 flex-col gap-2 rounded-md border border-line bg-panel p-3">
      <p className="text-meta text-fg-muted">
        {sources.length} of {candidates.length} candidates selected. {distanceLabel(metric.name)}.
      </p>
      <ol className="flex flex-col gap-[5px]">
        {sources.map((s) => {
          const extra = [
            s.images_dropped.length && `${s.images_dropped.length} image(s) dropped`,
            s.shared_asset_refs.length && `${s.shared_asset_refs.length} shared asset(s)`,
            s.assets.some((a) => !a.available) && "asset file unavailable",
          ].filter(Boolean);
          return (
            <li key={s.source_id} className="flex min-w-0 flex-col gap-0.5 rounded-sm bg-raised px-3 py-1.5 md:flex-row md:items-baseline md:gap-3">
              <span className="shrink-0 text-meta font-bold text-code-key">{s.source_id}</span>
              <span className="min-w-0 flex-1 break-words text-meta text-fg-2">
                {s.document.filename} {pagesLabel(s.pages)} {s.section_path.join(" > ")}
                {extra.length > 0 && <span className="block text-fg-muted">{extra.join(", ")}</span>}
              </span>
              <span className="shrink-0 text-meta text-fg-muted">{s.distance.toFixed(4)} · {s.text_tokens_estimated} tokens (estimated)</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
