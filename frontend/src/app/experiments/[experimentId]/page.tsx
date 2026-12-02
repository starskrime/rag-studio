"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useRef, useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { ACTIVE_STATUSES, cancelExperiment, experimentKeys, experimentStatus, getExperiment, RETRYABLE_STATUSES, runExperiment, TERMINAL_STATUSES, useExperimentStream, type ExperimentDetail } from "@/lib/experiments";
import { ManifestTab } from "./manifest-tab";
import { ProgressTab } from "./progress-tab";
import { ResultsTab } from "./results-tab";

export default function ExperimentPage() {
  const { experimentId } = useParams<{ experimentId: string }>();
  const queryClient = useQueryClient();
  const [live, setLive] = useState(false);
  const [tab, setTab] = useState("progress");
  const [variantId, setVariantId] = useState("");

  const { data, error, refetch } = useQuery<ExperimentDetail, ApiError>({
    queryKey: experimentKeys.detail(experimentId),
    queryFn: () => getExperiment(experimentId),
    // The stream is the fast path; poll only while it is down.
    refetchInterval: (query) => (!live && query.state.data && ACTIVE_STATUSES.includes(query.state.data.status) ? 3000 : false),
  });
  const active = !!data && ACTIVE_STATUSES.includes(data.status);
  useExperimentStream(experimentId, active, setLive);

  const update = (detail: ExperimentDetail) => queryClient.setQueryData(experimentKeys.detail(experimentId), detail);
  // A ref, not isPending: the mutation state reaches the button one tick after the click, so a fast double click would send twice.
  const starting = useRef(false);
  const run = useMutation<ExperimentDetail, ApiError, boolean>({
    mutationFn: (retryFailed) => runExperiment(experimentId, retryFailed),
    onSuccess: update,
    onSettled: () => { starting.current = false; },
  });
  const start = (retryFailed: boolean) => {
    if (starting.current) return;
    starting.current = true;
    run.mutate(retryFailed);
  };
  const cancel = useMutation<ExperimentDetail, ApiError>({ mutationFn: () => cancelExperiment(experimentId), onSuccess: update });

  if (error && !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!data) return <Skeleton role="status" aria-busy="true" aria-label="Loading experiment" className="h-64" />;

  const badge = experimentStatus(data.status);
  const busy = run.isPending || cancel.isPending;
  const { failed, cancelled, pending } = data.counts;
  const canRetry = RETRYABLE_STATUSES.includes(data.status) && failed + cancelled + pending > 0;
  const failure = run.error ?? cancel.error;

  return (
    <div className="flex flex-col gap-4">
      <StatusAnnouncer message={`Experiment ${badge.label}`} />
      <PageHeader
        trail={[{ label: "Experiments", href: "/experiments" }, { label: data.name }]}
        title={data.name}
        subtitle={`${data.variants.length} variants - ${data.repetitions} repetitions - ${data.planned} planned results`}
        actions={
          <>
            <StatusBadge status={badge.status} label={badge.label} />
            {active && !live && <Badge variant="outline" role="status" className="border-warning text-warning">Reconnecting</Badge>}
            {TERMINAL_STATUSES.includes(data.status) && <Button asChild variant="outline" className="max-md:h-10"><Link href={`/experiments/${experimentId}/results`}>Results and comparison</Link></Button>}
            {data.status === "draft" && <Button className="max-md:h-10" disabled={busy} onClick={() => start(false)}>Run</Button>}
            {canRetry && <Button variant="outline" className="max-md:h-10" disabled={busy} onClick={() => start(true)}>{failed > 0 ? "Retry failed" : "Resume unfinished"}</Button>}
            {active && (
              <ConfirmDialog
                trigger={<Button variant="outline" className="max-md:h-10" disabled={busy}>Cancel</Button>}
                title="Cancel this experiment?"
                description="Unfinished rows are cancelled; finished results are kept and the cancelled rows can be run again later."
                confirmLabel="Cancel experiment"
                onConfirm={async () => void (await cancel.mutateAsync())}
              />
            )}
          </>
        }
      />
      {failure && <ErrorState error={failure} onRetry={() => (run.error ? start(run.variables ?? false) : cancel.mutate())} />}
      {data.error && <p role="alert" className="text-error">{data.error.code}: {data.error.message}</p>}
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="max-w-full justify-start overflow-x-auto">
          <TabsTrigger value="progress">Progress</TabsTrigger>
          <TabsTrigger value="results">Results</TabsTrigger>
          <TabsTrigger value="manifest">Manifest</TabsTrigger>
        </TabsList>
        <TabsContent value="progress">
          <ProgressTab detail={data} onOpenVariant={(id) => { setVariantId(id); setTab("results"); }} />
        </TabsContent>
        <TabsContent value="results">
          <ResultsTab detail={data} variantId={variantId} onVariant={setVariantId} />
        </TabsContent>
        <TabsContent value="manifest">
          <ManifestTab detail={data} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
