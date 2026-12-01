"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import type { ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { JsonViewer } from "@/components/json-viewer";
import { Skeleton } from "@/components/ui/skeleton";
import { getSnapshot } from "@/lib/explorer";
import type { Message, RetrievalRun } from "@/lib/chat";

const unavailable = "unavailable";
type Tokens = { input_tokens?: number; output_tokens?: number } | null | undefined;

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
    <h3 className="text-meta font-bold text-fg">{title}</h3>
    {children}
  </section>
);
const Tile = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="min-w-0 rounded-md border border-line bg-card px-2.5 py-2">
    <p className="text-[10px] text-fg-2">{label}</p>
    <p className="break-words text-body font-bold text-fg">{value}</p>
  </div>
);
const tokens = (t: Tokens) => (t && t.input_tokens != null ? `${t.input_tokens} in / ${t.output_tokens ?? unavailable} out` : unavailable);
const ms = (v: number | null | undefined) => (v == null ? unavailable : `${v} ms`);

export function InspectorPane({ message, run }: { message: Message; run: RetrievalRun }) {
  const { generation: gen, usage, latency_ms: latency, cost } = message;
  const snapshot = useQuery({ queryKey: ["snapshot", gen?.snapshot_id], queryFn: () => getSnapshot(gen?.snapshot_id as string), enabled: !!gen });
  const params = (snapshot.data?.canonical as { config?: { effective?: { generation?: Record<string, unknown> } } } | undefined)?.config?.effective?.generation;
  const embedding = usage?.query_embedding as { tokens?: number } | undefined;

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <Panel title="Query">
        <p className="break-words text-meta text-fg">{run.query}</p>
        <p className="break-words text-[10px] text-fg-2">Rewrite: {run.rewrite_status}{run.rewritten_query ? ` - ${run.rewritten_query}` : ""}</p>
      </Panel>
      <Panel title={`Candidates (${run.candidates.length})`}>
        <p className="text-[10px] text-fg-2">Distance by {run.metric.name}: lower is closer, not a normalized similarity. Top {run.top_k}{run.score_threshold != null ? `, threshold ${run.score_threshold}` : ""}.</p>
        <ol className="flex flex-col gap-1">
          {run.candidates.map((c) => (
            <li key={c.chunk_id} className="flex h-[25px] items-center gap-2 rounded-[3px] bg-raised px-2 text-[9px]">
              <span className="w-5 text-code-key">#{c.rank}</span>
              <code className="font-mono text-fg-2">{c.chunk_id.slice(0, 8)}</code>
              <span className="text-fg-2">{c.distance.toFixed(4)}</span>
              <span className={c.selected ? "ml-auto text-success" : "ml-auto truncate text-fg-muted"}>{c.selected ? "selected" : (c.dropped_reason ?? "not selected")}</span>
            </li>
          ))}
        </ol>
      </Panel>
      <Panel title="Selected context">
        <p className="text-meta text-fg-2">
          Tokens {run.budgets.tokens.used} of {run.budgets.tokens.limit} (estimated), images {run.budgets.images.used} of {run.budgets.images.limit}
          {run.selected_sources.some((s) => s.images_dropped.length > 0) && `, ${run.selected_sources.reduce((n, s) => n + s.images_dropped.length, 0)} dropped`}.
        </p>
        <ul className="text-[10px] text-fg-2">
          {run.selected_sources.map((s) => <li key={s.source_id} className="truncate">{s.source_id}: {s.document.filename}{s.pages.length > 0 && `, page ${s.pages.join(", ")}`}</li>)}
        </ul>
      </Panel>
      <Panel title="Versions">
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[10px] text-fg-2 [&_dd]:min-w-0 [&_dd]:break-all [&_dd]:font-mono [&_dd]:text-fg">
          <dt>Answer prompt</dt>
          <dd>{gen?.prompt_version_id ? <Link href="/prompts" className="text-brand underline">{gen.prompt_version_id.slice(0, 8)} rev {gen.prompt_revision} #{gen.prompt_hash?.slice(0, 8)}</Link> : unavailable}</dd>
          <dt>Config version</dt>
          <dd>{gen?.config_version_id ?? unavailable}</dd>
          <dt>Retrieval snapshot</dt>
          <dd>{run.retrieval_snapshot_id}</dd>
          <dt>Generation snapshot</dt>
          <dd>{gen?.snapshot_id ?? unavailable}</dd>
        </dl>
      </Panel>
      <Panel title="Model and parameters">
        <p className="text-meta text-fg">{gen?.model ?? message.model ?? "none (no evidence, no model call)"}</p>
        {params && <p className="break-words font-mono text-[10px] text-fg-2">{Object.entries(params).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join("  ")}</p>}
      </Panel>
      <div className="grid grid-cols-2 gap-2">
        <Tile label="Answer tokens" value={tokens(usage?.answer as Tokens)} />
        <Tile label="Rewrite tokens" value={tokens(usage?.rewrite as Tokens)} />
        <Tile label="Query embedding" value={embedding?.tokens != null ? `${embedding.tokens} (estimated)` : unavailable} />
        <Tile label="Cost" value={cost?.amount != null ? `${cost.amount} ${cost.currency}` : "unavailable (no price configured)"} />
        <Tile label="First token" value={ms(latency?.ttft)} />
        <Tile label="Retrieval" value={ms(latency?.retrieval)} />
        <Tile label="Generation" value={ms(latency?.generation)} />
        <Tile label="Total" value={ms(latency?.total)} />
      </div>
      <Panel title="Execution snapshot">
        {snapshot.data ? <div className="[&>div]:rounded [&>div]:text-[10px]"><JsonViewer value={snapshot.data.canonical} /></div> : gen ? <Skeleton aria-busy="true" className="h-24" /> : <EmptyState title="No snapshot" description="This answer has no generation snapshot." />}
      </Panel>
    </div>
  );
}
