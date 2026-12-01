"use client";

import { useQuery } from "@tanstack/react-query";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { DocDetail } from "@/lib/documents";
import { formatBytes } from "@/lib/documents";
import { getElements, getRunChunks, listSource, MODALITIES, PAGE_SIZE, skipLabel, useUrlParams, type Modality } from "@/lib/stage-lists";
import { useState, type ReactNode } from "react";
import { stageLabel } from "@/lib/stages";
import { Waiting } from "./sample-panel";
import { SummarizeList } from "./summarize-panel";

const OUTCOME_STYLE: Record<string, string> = {
  completed: "border-line text-fg-2",
  skipped: "border-success-line bg-success-bg text-success",
  failed: "border-error text-error",
};

export function OutcomeBadge({ status, reason }: { status: string | null; reason: string | null }) {
  const label = skipLabel({ status, skip_reason: reason });
  return label && status ? (
    <Badge variant="outline" className={OUTCOME_STYLE[status]}>
      {label}
    </Badge>
  ) : null;
}

/** One list row as in the mockup: cyan category label, truncated text, selected row ringed. */
export function OutputRow({ label, text, badge, selected, onSelect }: { label: string; text: string; badge?: ReactNode; selected: boolean; onSelect: () => void }) {
  return (
    <li>
      <button
        type="button"
        aria-current={selected || undefined}
        onClick={onSelect}
        className={`flex min-h-8 w-full items-center gap-3 rounded-md bg-raised px-2.5 py-1 text-left max-md:min-h-10 ${selected ? "ring-2 ring-brand" : ""}`}
      >
        <span className="w-24 shrink-0 truncate text-meta text-code-key">{label}</span>
        <span className="min-w-0 flex-1 truncate text-fg-2">{text || "(no text)"}</span>
        {badge}
      </button>
    </li>
  );
}

function ElementOrChunkList({ runId, stage, waiting }: { runId: string; stage: string; waiting: boolean }) {
  const url = useUrlParams();
  const modality = MODALITIES.find((m) => m === url.get("modality")) ?? "all";
  const item = url.get("item");
  const [offset, setOffset] = useState(0);
  const { kind, params } = listSource(stage, modality);
  const list = useQuery<{ rows: { id: string; label: string; text: string; status: string | null; reason: string | null }[]; total: number }, ApiError>({
    queryKey: ["stage-list", runId, stage, modality, offset],
    queryFn: async () => {
      if (kind === "elements") {
        const page = await getElements(runId, { ...params, offset });
        return { total: page.total, rows: page.items.map((e) => ({ id: e.element_id, label: e.category, text: e.text, status: null, reason: null })) };
      }
      const page = await getRunChunks(runId, { ...params, offset });
      return {
        total: page.total,
        rows: page.items.map((c) => ({ id: c.chunk_id, label: c.section || `Chunk ${c.ordinal}`, text: c.preview, status: c.summarization_status, reason: c.skipped_reason })),
      };
    },
  });
  const choose = (next: Modality) => {
    setOffset(0);
    url.set({ modality: next === "all" ? undefined : next, item: undefined });
  };

  return (
    <div className="flex flex-col gap-3">
      <div role="group" aria-label="Modality filter" className="flex flex-wrap gap-2">
        {MODALITIES.map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={m === modality}
            onClick={() => choose(m)}
            className={`h-8 rounded-full border px-3 text-meta capitalize max-md:h-10 ${m === modality ? "border-brand bg-running-bg text-fg" : "border-line text-fg-2"}`}
          >
            {m}
          </button>
        ))}
      </div>
      {list.error?.code === "partition_not_run" && waiting ? (
        <Waiting>Waiting for the partition output of this run.</Waiting>
      ) : list.error ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : !list.data ? (
        <Skeleton aria-busy="true" className="h-40" />
      ) : list.data.rows.length === 0 ? (
        <EmptyState
          title="No outputs for this stage yet"
          description={modality === "all" ? "This stage has not produced any items. Check its attempts on the right." : `Nothing matches the ${modality} filter.`}
          action={
            modality === "all" ? undefined : (
              <button type="button" className="h-8 rounded-md border border-line px-3 max-md:h-10" onClick={() => choose("all")}>
                Show all
              </button>
            )
          }
        />
      ) : (
        <>
          <ul className="flex flex-col gap-1.5">
            {list.data.rows.map((row) => (
              <OutputRow
                key={row.id}
                label={row.label}
                text={row.text}
                badge={<OutcomeBadge status={row.status} reason={row.reason} />}
                selected={row.id === item}
                onSelect={() => url.set({ item: row.id })}
              />
            ))}
          </ul>
          <Pager offset={offset} shown={list.data.rows.length} total={list.data.total} pageSize={PAGE_SIZE} onChange={setOffset} />
        </>
      )}
    </div>
  );
}

/** The left pane: the list of what the selected stage produced, or the document facts for upload. */
export function StageOutputs({ runId, stage, doc, running, waiting }: { runId: string; stage: string; doc?: DocDetail; running: boolean; waiting: boolean }) {
  const { kind } = listSource(stage, "all");
  return (
    <section aria-labelledby="outputs-heading" className="flex flex-col gap-3">
      <h2 id="outputs-heading" className="font-bold">
        {stageLabel(stage)} output
      </h2>
      {kind === "upload" ? (
        doc ? (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-fg-2">
            <dt className="text-fg-muted">Filename</dt>
            <dd className="break-all">{doc.filename}</dd>
            <dt className="text-fg-muted">Size</dt>
            <dd>{formatBytes(doc.size_bytes)}</dd>
            <dt className="text-fg-muted">Checksum</dt>
            <dd className="break-all font-mono text-meta">{doc.checksum}</dd>
            <dt className="text-fg-muted">Pages</dt>
            <dd>{doc.page_count ?? "unavailable"}</dd>
          </dl>
        ) : (
          <Skeleton aria-busy="true" className="h-24" />
        )
      ) : kind === "representations" ? (
        <SummarizeList runId={runId} running={running} />
      ) : (
        <ElementOrChunkList key={stage} runId={runId} stage={stage} waiting={waiting} />
      )}
    </section>
  );
}
