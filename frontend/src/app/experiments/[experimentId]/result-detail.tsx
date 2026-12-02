import type { ReactNode } from "react";
import { JsonViewer } from "@/components/json-viewer";
import { StatusBadge } from "@/components/status-badge";
import { formatCost, RESULT_BADGE, type ResultRow } from "@/lib/experiments";

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1">
      <h3 className="text-meta font-bold text-fg">{title}</h3>
      {children}
    </section>
  );
}

const text = (value: string) => <p className="whitespace-pre-wrap break-words rounded-sm bg-canvas p-3 text-fg-2">{value}</p>;

/** One question of one variant: what was sent, what came back and every attempt, from the stored row. */
export function ResultDetail({ row, variantLabel }: { row: ResultRow | null; variantLabel: string }) {
  if (!row) return <p className="text-fg-2">Select a question to see its answer, candidates, citations and attempts.</p>;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-meta font-bold text-fg">{variantLabel} - repetition {row.repetition} - {row.case_id}</h2>
        <StatusBadge status={RESULT_BADGE[row.status]} label={row.status} />
      </div>
      {row.error_code && <p role="alert" className="text-meta text-error">{row.error_code}: {row.error_message}</p>}
      <Block title="Question">{row.question_sent ? text(row.question_sent) : <p className="text-fg-muted">Not asked yet.</p>}</Block>
      {row.rewritten_query && <Block title="Rewritten query">{text(row.rewritten_query)}</Block>}
      {row.history_sent && row.history_sent.length > 0 && <Block title="History sent"><JsonViewer value={row.history_sent} /></Block>}
      {row.answer !== null && <Block title="Answer">{text(row.answer)}</Block>}
      {row.citations !== null && <Block title="Citations"><JsonViewer value={row.citations} /></Block>}
      {row.selected_sources && <Block title="Selected sources"><JsonViewer value={row.selected_sources} /></Block>}
      {row.candidates && <Block title="Candidates"><JsonViewer value={row.candidates} /></Block>}
      <Block title="Attempts"><JsonViewer value={row.attempts} /></Block>
      <p className="text-meta text-fg-muted">
        {row.total_ms === null ? "No timing" : `${(row.total_ms / 1000).toFixed(1)} s`} - cost {formatCost(row.cost_usd === null ? null : Number(row.cost_usd))}
      </p>
    </div>
  );
}
