"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StageTimeline } from "@/components/stage-timeline";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { getKb, type ApiError } from "@/lib/api";
import { getDocument } from "@/lib/documents";
import { getRunHistory, getSnapshot, stageLine, withParams, type Snapshot } from "@/lib/explorer";
import { hrefWithKb } from "@/lib/nav";
import { cancelRun, getRun, getRunStages, isTerminal, latestPerStage, retryRun, stageCount, useRunStream, type Run, type RunStage } from "@/lib/runs";
import { listSource } from "@/lib/stage-lists";
import { ChunkPanel, ElementInspector, EvidencePane } from "./element-inspector";
import { ErrorLine, StageDetail, stageLabel } from "./stage-detail";
import { StageOutputs } from "./stage-outputs";
import { SummarizeInspector } from "./summarize-panel";

// The mockup's four metric cards; each shows one real `counts` key of the stage that reports it.
const METRICS = [
  ["Elements", "partition", "elements"],
  ["Chunks", "chunk", "chunks"],
  ["Images", "partition", "images"],
  ["Tables", "partition", "tables"],
] as const;
const POLL_MS = 2000;
const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";

/** The pipeline explorer for `?run=`: header with status and actions, metrics, the live stage timeline and the selected stage. */
export function Explorer({ id }: { id: string }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams().toString();
  const [snapshotOpen, setSnapshotOpen] = useState(false);
  const [live, setLive] = useState(false);

  const run = useQuery<Run, ApiError>({
    queryKey: ["run", id],
    queryFn: () => getRun(id),
    refetchInterval: (query) => (!live && query.state.data && !isTerminal(query.state.data.status) ? POLL_MS : false),
  });
  const active = !!run.data && !isTerminal(run.data.status);
  const progress = useRunStream(id, active, setLive);
  const stages = useQuery<RunStage[], ApiError>({
    queryKey: ["run-stages", id],
    queryFn: () => getRunStages(id),
    refetchInterval: active && !live ? POLL_MS : false,
  });
  const documentId = run.data?.document_id;
  const document = useQuery({ queryKey: ["document", documentId], queryFn: () => getDocument(documentId as string), enabled: !!documentId });
  const kbId = document.data?.knowledge_base_id;
  const kb = useQuery({ queryKey: ["kb", kbId], queryFn: () => getKb(kbId as string), enabled: !!kbId });
  const history = useQuery({ queryKey: ["run-history", documentId], queryFn: () => getRunHistory(documentId as string), enabled: !!documentId });
  const snapshotId = run.data?.snapshot_id;
  const snapshot = useQuery<Snapshot, ApiError>({ queryKey: ["snapshot", snapshotId], queryFn: () => getSnapshot(snapshotId as string), enabled: snapshotOpen && !!snapshotId });

  const refresh = () => Promise.all([run.refetch(), stages.refetch(), queryClient.invalidateQueries({ queryKey: ["run-history", documentId] })]);
  const retry = useMutation<Run, ApiError, void>({ mutationFn: () => retryRun(id), onSuccess: refresh });

  if (run.error?.code === "run_not_found") {
    return (
      <EmptyState
        title="Run not found"
        description="This run does not exist or was deleted with its document."
        action={
          <Button asChild variant="outline" size="sm" className="max-md:h-10">
            <Link href="/documents">Go to Documents</Link>
          </Button>
        }
      />
    );
  }
  const error = run.error ?? stages.error;
  if (error) return <ErrorState error={error} onRetry={() => void refresh()} />;
  if (!run.data || !stages.data) return <Skeleton aria-busy="true" className="h-64" />;

  const { data: current } = run;
  const rows = latestPerStage(stages.data);
  // The stage that needs attention: the first one not finished, else the last.
  const focus = rows.find((row) => row.status !== "completed" && row.status !== "skipped") ?? rows[rows.length - 1];
  const selected = rows.find((row) => row.stage === new URLSearchParams(search).get("stage")) ?? focus;
  const itemId = new URLSearchParams(search).get("item");
  const { kind } = listSource(selected.stage, "all");
  const retryable = current.status === "failed" || current.status === "cancelled";
  const doc = document.data;
  const showPdf = new URLSearchParams(search).get("pdf") === "1";
  const href = (patch: Record<string, string | undefined>) => `${pathname}?${withParams(search, patch)}`;

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[
          { label: "Knowledge Bases", href: "/knowledge-bases" },
          { label: kb.data?.name ?? "Knowledge base", href: kbId ? hrefWithKb("/documents", kbId) : undefined },
          { label: "Pipeline" },
        ]}
        title="Document ingestion"
        subtitle={doc?.format === "pdf" && doc.page_count ? `${current.filename} · ${doc.page_count} pages` : `${current.filename} · ${doc?.format.toUpperCase() ?? "file"} · version ${current.version_number}`}
        actions={
          <>
            <StatusBadge status={current.status} />
            {history.data && history.data.items.length > 1 && (
              <select aria-label="Run history" className={SELECT} value={id} onChange={(event) => router.push(href({ run: event.target.value }))}>
                {history.data.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    v{item.version_number} · {new Date(item.created_at).toLocaleString()} · {item.status}
                  </option>
                ))}
              </select>
            )}
            <Sheet open={snapshotOpen} onOpenChange={setSnapshotOpen}>
              <SheetTrigger asChild>
                <Button variant="outline" size="sm" className="max-md:h-10">
                  Snapshot
                </Button>
              </SheetTrigger>
              <SheetContent className="overflow-y-auto p-4 sm:max-w-xl">
                <SheetHeader className="p-0">
                  <SheetTitle>Configuration snapshot</SheetTitle>
                  <SheetDescription>The immutable configuration this run executed with.</SheetDescription>
                </SheetHeader>
                {snapshot.error ? <ErrorState error={snapshot.error} onRetry={() => void snapshot.refetch()} /> : snapshot.data ? <JsonViewer value={snapshot.data.canonical} /> : <Skeleton aria-busy="true" className="h-40" />}
              </SheetContent>
            </Sheet>
            <Button variant="outline" size="sm" className="max-md:h-10" aria-pressed={showPdf} onClick={() => router.replace(href({ pdf: showPdf ? undefined : "1" }))}>
              {showPdf ? "Hide" : "Show"} {doc?.format === "pdf" ? "PDF" : "original"}
            </Button>
            {retryable && (
              <Button size="sm" className="max-md:h-10" disabled={retry.isPending} onClick={() => retry.mutate()}>
                Retry
              </Button>
            )}
            {active && (
              <ConfirmDialog
                title="Cancel this run?"
                description="The current stage stops at its next checkpoint. Finished stages keep their results and the run can be retried."
                confirmLabel="Cancel run"
                trigger={
                  <Button variant="outline" size="sm" className="max-md:h-10">
                    Cancel
                  </Button>
                }
                onConfirm={async () => {
                  await cancelRun(id);
                  await refresh();
                }}
              />
            )}
          </>
        }
      />
      <StatusAnnouncer message={`Run ${current.status}. ${stageLabel(focus.stage)}: ${focus.status}.`} />
      <p role="status" aria-live="polite" className={active && !live ? "w-fit rounded-md border border-warning px-2 py-0.5 text-meta text-warning" : "sr-only"}>
        {active && !live ? "Reconnecting to live updates..." : ""}
      </p>
      {retry.error && <ErrorState error={retry.error} onRetry={() => retry.mutate()} />}
      {current.error && !rows.some((row) => row.error) && <ErrorLine error={current.error} />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {METRICS.map(([label, stage, key]) => (
          <MetricCard key={label} label={label} value={stageCount(rows, stage, key)} />
        ))}
      </div>
      <section aria-labelledby="timeline-heading" className="flex flex-col gap-2">
        <h2 id="timeline-heading" className="text-body font-bold">
          Pipeline execution
        </h2>
        <StageTimeline
          stages={rows.map((row) => ({ id: row.stage, label: stageLabel(row.stage), status: row.status, line: stageLine(row) }))}
          selectedId={selected.stage}
          onSelect={(stage) => router.replace(href({ stage, modality: undefined, status: undefined, item: undefined }))}
        />
      </section>
      {current.status === "pending" ? (
        <EmptyState title="Waiting for the worker" description="The run is queued. Stages start as soon as a worker picks it up." />
      ) : (
        <SplitPane
          leftSize={48}
          showRight={!!itemId}
          tabLabels={["Output", "Inspector"]}
          left={<StageOutputs key={selected.stage} runId={id} stage={selected.stage} doc={doc} running={selected.status === "running"} />}
          right={
            <StageDetail
              attempts={stages.data.filter((row) => row.stage === selected.stage)}
              progress={progress[selected.stage]}
              onRetry={() => retry.mutate()}
              retrying={retry.isPending}
            >
              {!itemId ? (
                kind === "upload" ? null : <p className="text-fg-muted">Select an item in the list to inspect it.</p>
              ) : kind === "elements" ? (
                <ElementInspector runId={id} elementId={itemId} />
              ) : kind === "chunks" ? (
                <ChunkPanel runId={id} chunkId={itemId} />
              ) : (
                <SummarizeInspector chunkId={itemId} onRetry={() => retry.mutate()} retrying={retry.isPending} />
              )}
            </StageDetail>
          }
        />
      )}
      {showPdf && current.document_id && (
        <section aria-label="Original document" className="rounded-lg border border-line p-4">
          <EvidencePane runId={id} documentId={current.document_id} kind={kind} itemId={itemId} />
        </section>
      )}
    </div>
  );
}
