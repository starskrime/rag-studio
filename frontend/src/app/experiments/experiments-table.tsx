"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { evalKeys, listDatasets } from "@/lib/evaluation-datasets";
import { EXPERIMENT_STATUSES, experimentKeys, experimentStatus, listExperiments, type Experiment } from "@/lib/experiments";
import type { Page } from "@/lib/prompts";

const PAGE_SIZE = 25;
const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";

export function ExperimentsTable({ datasetVersionId: initialVersion = "" }: { datasetVersionId?: string } = {}) {
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState("");
  const [datasetVersionId, setDatasetVersionId] = useState(initialVersion);
  const filtered = !!status || !!datasetVersionId;

  const datasets = useQuery({ queryKey: evalKeys.list({ includeArchived: true, offset: 0 }), queryFn: () => listDatasets({ limit: 200, offset: 0, includeArchived: true }) });
  const { data, error, isPending, refetch } = useQuery<Page<Experiment>, ApiError>({
    queryKey: experimentKeys.list({ status, datasetVersionId, offset }),
    queryFn: () => listExperiments({ status, datasetVersionId, limit: PAGE_SIZE, offset }),
    placeholderData: keepPreviousData,
  });

  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (isPending) {
    return (
      <div role="status" aria-busy="true" aria-label="Loading experiments" className="flex flex-col gap-2">
        {[0, 1, 2].map((row) => (
          <Skeleton key={row} className="h-11" />
        ))}
      </div>
    );
  }
  if (data.total === 0 && !filtered) {
    return (
      <EmptyState
        title="No experiments yet"
        description="An experiment runs several variants over the same dataset version and index."
        action={
          <Button asChild className="max-md:h-10">
            <Link href="/experiments/new">New experiment</Link>
          </Button>
        }
      />
    );
  }

  return (
    <section aria-label="Experiments" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-meta font-bold text-fg">Execution history</h2>
        <div className="flex flex-wrap gap-2">
          <select aria-label="Filter by status" className={SELECT} value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
            <option value="">All statuses</option>
            {EXPERIMENT_STATUSES.map((value) => (
              <option key={value} value={value}>{experimentStatus(value).label}</option>
            ))}
          </select>
          <select aria-label="Filter by dataset version" className={SELECT} value={datasetVersionId} onChange={(event) => { setDatasetVersionId(event.target.value); setOffset(0); }}>
            <option value="">All dataset versions</option>
            {datasets.data?.items.flatMap((dataset) => (dataset.latest_version ? [{ id: dataset.latest_version.id, label: `${dataset.name} r${dataset.latest_version.revision}` }] : [])).map((option) => (
              <option key={option.id} value={option.id}>{option.label}</option>
            ))}
          </select>
        </div>
      </div>
      {data.items.length === 0 ? (
        <p className="px-3 py-6 text-center text-fg-2">No experiment matches these filters.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-2xl border-separate border-spacing-y-1 text-left text-meta">
            <thead className="text-fg-muted">
              <tr>
                <th className="px-3 font-medium">Name</th>
                <th className="px-3 font-medium">Status</th>
                <th className="px-3 text-right font-medium">Variants</th>
                <th className="px-3 text-right font-medium">Cases</th>
                <th className="px-3 text-right font-medium">Repetitions</th>
                <th className="px-3 text-right font-medium">Succeeded</th>
                <th className="px-3 font-medium">Created</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((experiment) => {
                const badge = experimentStatus(experiment.status);
                return (
                  <tr key={experiment.id} className="h-[25px] bg-raised text-fg-2">
                    <td className="max-w-64 rounded-l-sm px-3 py-1.5 font-semibold text-code-key">
                      <Link href={`/experiments/${experiment.id}`} title={experiment.name} className="inline-block max-w-full truncate hover:underline max-md:min-h-10 max-md:leading-10">
                        {experiment.name}
                      </Link>
                    </td>
                    <td className="px-3"><StatusBadge status={badge.status} label={badge.label} /></td>
                    <td className="px-3 text-right">{experiment.variants}</td>
                    <td className="px-3 text-right">{experiment.cases}</td>
                    <td className="px-3 text-right">{experiment.repetitions}</td>
                    <td className="px-3 text-right">{experiment.succeeded} of {experiment.planned}</td>
                    <td className="rounded-r-sm px-3">{new Date(experiment.created_at).toLocaleString()}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {data.total > PAGE_SIZE && <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />}
    </section>
  );
}
