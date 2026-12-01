"use client";

import { EmptyState } from "@/components/empty-state";
import { EvidenceView } from "@/components/evidence-view";
import { toBoxes, type Citation, type RunSource } from "@/lib/chat";
import { cn } from "@/lib/utils";

type Props = { messageId: string; sources: RunSource[]; citations: Citation[]; active: string; onSelect: (sourceId: string) => void };

/** The sources the model saw for one answer, with the original evidence of the open one below the cards. */
export function SourcesPane({ messageId, sources, citations, active, onSelect }: Props) {
  if (sources.length === 0) return <EmptyState title="No sources yet" description="Sources appear when an answer is retrieved." />;
  const open = sources.find((s) => s.source_id === active);
  const cited = citations.find((c) => c.source_id === active);
  const page = cited?.primary_page ?? open?.pages[0];

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <p className="text-[10px] text-fg-2">Each chip is a valid source reference; claim support is not verified.</p>
      <ul className="flex flex-col gap-2">
        {sources.map((s) => {
          const isCited = citations.some((c) => c.source_id === s.source_id);
          return (
            <li key={s.source_id}>
              <button
                type="button"
                aria-pressed={s.source_id === active}
                onClick={() => onSelect(s.source_id)}
                className={cn("flex w-full min-w-0 flex-col gap-1 rounded-md border border-line bg-card p-2 text-left focus-visible:outline-2 focus-visible:outline-brand", s.source_id === active && "border-brand")}
              >
                <span className="flex flex-wrap items-center gap-2">
                  <span className="rounded-[3px] border border-brand bg-running-bg px-1 text-[10px] text-code-key">{s.source_id}</span>
                  <span className="min-w-0 truncate text-meta font-bold text-fg">{s.document.filename}</span>
                  {isCited && <span className="rounded-[3px] bg-success-bg px-1 text-[10px] text-success">cited</span>}
                  {!s.evidence_available && <span className="rounded-[3px] border border-line px-1 text-[10px] text-error">source deleted</span>}
                </span>
                {s.section_path.length > 0 && <span className="truncate text-[10px] text-fg-2">{s.section_path.join(" > ")}</span>}
                <span className="text-[10px] text-fg-2">
                  {s.pages.length > 0 && `page ${s.pages.join(", ")} - `}distance {s.distance.toFixed(3)}
                </span>
                {s.assets.some((a) => a.available) && (
                  <span className="flex flex-wrap gap-1.5">
                    {s.assets.filter((a) => a.available).map((a) => (
                      // eslint-disable-next-line @next/next/no-img-element -- our own artifact URL, sized by CSS
                      <img key={a.asset_id} src={a.url} loading="lazy" alt={`${a.kind}${a.page ? ` on page ${a.page}` : ""}`} className="h-16 max-w-full rounded border border-line bg-white object-contain" />
                    ))}
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ul>
      {open &&
        (open.evidence_available ? (
          <EvidenceView key={`${messageId}:${open.source_id}`} documentId={open.document.id} page={page} boxes={cited ? toBoxes(cited) : []} boxesUnavailable={!!cited && cited.element_refs.length > cited.bbox_frac.length} caption={open.text} />
        ) : (
          <p role="status" className="rounded-md border border-line p-3 text-fg-2">Source deleted: the chunk behind {open.source_id} no longer exists.</p>
        ))}
    </div>
  );
}
