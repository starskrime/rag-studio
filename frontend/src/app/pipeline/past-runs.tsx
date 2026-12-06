"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { hrefWithKb } from "@/lib/nav";
import { rerunHref } from "@/lib/runs";
import { getKbRunHistory, type RunHistory } from "@/lib/explorer";

const PAGE_SIZE = 20;

/** The knowledge base's runs, newest first; each row opens the run's stored timeline, config and outputs. */
export function PastRuns({ kbId }: { kbId: string }) {
  const headingId = useId();
  const [offset, setOffset] = useState(0);
  const { data, error, isPending, refetch } = useQuery<RunHistory, ApiError>({
    queryKey: ["kb-runs", kbId, offset],
    queryFn: () => getKbRunHistory(kbId, offset, PAGE_SIZE),
    placeholderData: keepPreviousData,
  });

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <h2 id={headingId} className="font-semibold">
        Past runs
      </h2>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending ? (
        <Skeleton aria-busy="true" className="h-24" />
      ) : data.total === 0 ? (
        <EmptyState title="No runs yet" description="Start one with New run; every finished run stays here with its inputs, config, stages and outputs." />
      ) : (
        <>
          <ul className="flex flex-col divide-y divide-line rounded-md border border-line">
            {data.items.map((run) => (
              <li key={run.id} className="flex items-center">
                <Link
                  href={hrefWithKb(`/pipeline?run=${run.id}`, kbId)}
                  className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 hover:bg-raised focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring"
                >
                  <span className="min-w-0 flex-1 truncate font-medium">{run.filename}</span>
                  <span className="text-meta text-fg-muted">v{run.version_number}</span>
                  <StatusBadge status={run.status} />
                  <time dateTime={run.created_at} className="text-meta text-fg-muted">
                    {new Date(run.created_at).toLocaleString()}
                  </time>
                </Link>
                <Button asChild variant="outline" size="sm" className="mx-3 max-md:h-10">
                  <Link href={hrefWithKb(rerunHref(run), kbId)} aria-label={`Rerun ${run.filename} v${run.version_number}`}>Rerun</Link>
                </Button>
              </li>
            ))}
          </ul>
          {data.total > PAGE_SIZE && (
            <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />
          )}
        </>
      )}
    </section>
  );
}
