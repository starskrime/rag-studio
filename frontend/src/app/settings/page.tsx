"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { StatusSections } from "@/app/settings/status-sections";
import { getReady, type ApiError, type Ready } from "@/lib/api";

export default function SettingsPage() {
  const { data, error, isPending, isFetching, refetch, dataUpdatedAt } = useQuery<Ready, ApiError>({
    queryKey: ["ready"],
    queryFn: getReady,
    refetchInterval: 10_000,
  });

  const checks = Object.entries(data?.checks ?? {});
  const failing = checks.filter(([, check]) => !check.ok).map(([name]) => name);

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Settings" }]}
        title="Settings"
        subtitle="Service readiness"
        actions={
          <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => refetch()} disabled={isFetching}>
            <RefreshCw aria-hidden="true" className={isFetching ? "animate-spin" : undefined} />
            Refresh
          </Button>
        }
      />

      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-11" />
          ))}
        </div>
      ) : (
        <>
          <StatusAnnouncer message={failing.length ? `Failing checks: ${failing.join(", ")}` : "All checks passing"} />
          <div data-testid="overall-status" className="flex flex-wrap items-center gap-3">
            <StatusBadge
              status={data.status === "ok" ? "completed" : "failed"}
              label={data.status === "ok" ? "OK" : "Degraded"}
            />
            <span className="text-meta text-fg-muted">
              Last checked {new Date(dataUpdatedAt).toLocaleTimeString()}
            </span>
          </div>
          <div className="max-w-xs">
            <MetricCard label="Checks passing" value={`${checks.length - failing.length}/${checks.length}`} />
          </div>
          <ul aria-label="Readiness checks" className="flex flex-col gap-2">
            {checks.map(([name, check]) => (
              <li key={name} className="flex min-w-0 items-center gap-3 rounded-lg border border-line bg-card px-3 py-2.5">
                <StatusBadge status={check.ok ? "completed" : "failed"} label={check.ok ? "OK" : "Failed"} />
                <span className="shrink-0 font-semibold">{name}</span>
                {check.detail && (
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span tabIndex={0} className="min-w-0 flex-1 truncate text-fg-2 max-md:whitespace-normal max-md:break-words">
                        {check.detail}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent className="break-all">{check.detail}</TooltipContent>
                  </Tooltip>
                )}
              </li>
            ))}
          </ul>
          <StatusSections />
        </>
      )}
    </div>
  );
}
