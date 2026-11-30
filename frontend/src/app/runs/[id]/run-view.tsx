"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { StageTimeline } from "@/components/stage-timeline";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { cancelRun, getRun, getRunStages, isTerminal, latestPerStage, retryRun, useRunStream, type Run, type RunStage } from "@/lib/runs";
import { ErrorLine, StageDetail, stageLabel } from "./stage-detail";

// The mockup's four metric cards; each shows the summed real `counts` key, "-" when no stage reported it.
const METRICS = [
  ["Elements", "elements"],
  ["Chunks", "chunks"],
  ["Images", "images"],
  ["Tables", "tables"],
] as const;
const POLL_MS = 2000;

const total = (stages: RunStage[], key: string) => {
  const reported = stages.filter((row) => row.counts?.[key] !== undefined);
  return reported.length ? reported.reduce((sum, row) => sum + (row.counts?.[key] ?? 0), 0) : "-";
};

/** The live run: header with status and actions, metrics, stage timeline and the selected stage's detail. */
export function RunView({ id }: { id: string }) {
  const queryClient = useQueryClient();
  const [streaming, setStreaming] = useState(false);
  const [picked, setPicked] = useState<string>();

  const run = useQuery<Run, ApiError>({
    queryKey: ["run", id],
    queryFn: () => getRun(id),
    refetchInterval: (query) => (!streaming && query.state.data && !isTerminal(query.state.data.status) ? POLL_MS : false),
  });
  const active = !!run.data && !isTerminal(run.data.status);
  const stages = useQuery<RunStage[], ApiError>({
    queryKey: ["run-stages", id],
    queryFn: () => getRunStages(id),
    refetchInterval: active && !streaming ? POLL_MS : false,
  });
  const progress = useRunStream(id, active, setStreaming);

  const refresh = () => Promise.all([queryClient.invalidateQueries({ queryKey: ["run", id] }), queryClient.invalidateQueries({ queryKey: ["run-stages", id] })]);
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
  const selected = rows.find((row) => row.stage === picked) ?? focus;
  const retryable = current.status === "failed" || current.status === "cancelled";

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Documents", href: "/documents" }, { label: current.filename }, { label: "Run" }]}
        title="Document ingestion"
        subtitle={`${current.filename} · version ${current.version_number}`}
        actions={
          <>
            <StatusBadge status={current.status} />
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
      {retry.error && <ErrorState error={retry.error} onRetry={() => retry.mutate()} />}
      {current.error && !rows.some((row) => row.error) && <ErrorLine error={current.error} />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {METRICS.map(([label, key]) => (
          <MetricCard key={key} label={label} value={total(rows, key)} />
        ))}
      </div>
      <section aria-labelledby="timeline-heading" className="flex flex-col gap-2">
        <h2 id="timeline-heading" className="text-body font-bold">
          Pipeline execution
        </h2>
        <StageTimeline
          stages={rows.map((row) => ({ id: row.stage, label: stageLabel(row.stage), status: row.status }))}
          selectedId={selected.stage}
          onSelect={setPicked}
        />
      </section>
      <StageDetail
        attempts={stages.data.filter((row) => row.stage === selected.stage)}
        progress={progress[selected.stage]}
        onRetry={() => retry.mutate()}
        retrying={retry.isPending}
      />
    </div>
  );
}
