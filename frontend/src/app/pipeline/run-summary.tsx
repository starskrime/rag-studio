import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { MetricCard } from "@/components/metric-card";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { formatBytes, type Doc } from "@/lib/documents";
import { formatCost } from "@/lib/experiments";
import { formatDuration } from "@/lib/explorer";
import { hrefWithKb } from "@/lib/nav";
import { stageCount, type Run, type RunStage } from "@/lib/runs";

const TITLE = "Document ingested successfully";

/** The run's metric cards; a completed run also gets its totals and the way to the chat. `rows` holds the latest attempt of each stage. */
export function RunSummary({ run, rows, doc }: { run: Run; rows: RunStage[]; doc?: Doc }) {
  const completed = run.status === "completed";
  // Only a run that finishes while it is on screen is announced and scrolled to, not one opened from the history.
  const [openedCompleted] = useState(completed);
  const finishedHere = completed && !openedCompleted;
  const headline = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (finishedHere) headline.current?.scrollIntoView({ block: "nearest" });
  }, [finishedHere]);

  const cards: [label: string, value: string | number, hint?: string][] = [
    ["Elements", stageCount(rows, "partition", "elements"), "Partitions of the document"],
    ["Chunks", stageCount(rows, "chunk", "chunks")],
    ["Images", stageCount(rows, "partition", "images")],
    ["Tables", stageCount(rows, "partition", "tables")],
  ];
  if (completed) {
    const tokens = stageCount(rows, "summarize", "input_tokens", "output_tokens");
    const cost = stageCount(rows, "summarize", "cost");
    // The index stage counts every document of the index; this run's own records are the ones it prepared.
    const prepared = stageCount(rows, "prepare_documents", "eligible");
    const upserted = stageCount(rows, "index", "upserted");
    const indexed = typeof prepared === "number" && typeof upserted === "number" ? Math.min(prepared, upserted) : "unavailable";
    const embedRetried = rows.some((row) => row.stage === "embed" && row.attempt > 1);
    const untimed = rows.some((row) => row.status === "completed" && row.duration_ms === null);
    cards.unshift(["Document size", doc ? formatBytes(doc.size_bytes) : "unavailable"]);
    cards.push(
      ["Summaries", stageCount(rows, "summarize", "ai_completed", "cache_hits"), `${stageCount(rows, "summarize", "cache_hits")} reused, ${stageCount(rows, "summarize", "skipped_text_only")} text-only chunks skipped`],
      ["Embeddings", stageCount(rows, "embed", "texts", "reused"), `${stageCount(rows, "embed", "reused")} reused${embedRetried ? "; last attempt only" : ""}`],
      ["Indexed records", indexed, `Of this document; ${upserted} in the whole index`],
      ["AI tokens", tokens.toLocaleString(), `Summaries only, failed calls not counted${typeof cost === "number" ? `: ${formatCost(cost)}` : ""}`],
      ["Processing time", untimed ? "unavailable" : formatDuration(rows.reduce((sum, row) => sum + (row.duration_ms ?? 0), 0)), "Sum of finished stages, without waiting or failed attempts"],
    );
  }

  return (
    <section aria-label="Run summary" className="flex flex-col gap-3">
      <StatusAnnouncer message={finishedHere ? TITLE : ""} />
      {completed && (
        <div ref={headline} className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-body font-bold">{TITLE}</h2>
            <p className="text-meta text-fg-2">Chat answers from the index selected for this knowledge base.</p>
          </div>
          {doc && (
            <Button asChild size="sm" className="max-md:h-10">
              <Link href={hrefWithKb("/chat", doc.knowledge_base_id)}>Go to Chat Playground</Link>
            </Button>
          )}
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {cards.map(([label, value, hint]) => (
          <MetricCard key={label} label={label} value={value} hint={value === "unavailable" ? undefined : hint} />
        ))}
      </div>
    </section>
  );
}
