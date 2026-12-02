"use client";

import { useQuery } from "@tanstack/react-query";
import { FileUp, Library } from "lucide-react";
import Link from "next/link";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { KbSelector } from "@/components/kb-selector";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { StatusBadge, statuses, type Status } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { hrefWithKb } from "@/lib/nav";
import { formatMs, getOverview, getRecentExperiments, type Overview as OverviewData, type RecentExperiment } from "@/lib/overview";
import { experimentStatus } from "@/lib/experiments";
import { formatMetric } from "@/lib/evaluation-results";

const th = "px-2 py-1.5 text-left font-medium text-fg-muted";
const td = "px-2 py-1.5";

/** Latest experiments with real counts; a headline value is "unavailable" with its reason when the API sends null. */
function RecentExperiments() {
  const { data, error, isPending, refetch } = useQuery<RecentExperiment[], ApiError>({ queryKey: ["evaluation", "overview"], queryFn: getRecentExperiments });
  const value = (e: RecentExperiment, key: "recall_at_k" | "mrr" | "correctness") =>
    formatMetric({ value: e.headline[key], n: 0, denominator: 0, kind: "deterministic", unavailable_reason: e.headline.unavailable_reason }, "ratio");
  return (
    <section aria-label="Recent experiments">
      <h2 className="mb-1 text-body font-semibold">Recent experiments</h2>
      {error ? <ErrorState error={error} onRetry={() => refetch()} /> : isPending ? <Skeleton aria-busy="true" aria-label="Loading experiments" className="h-20" /> : data.length === 0 ? (
        <EmptyState title="No experiments yet" description="Run an experiment to compare retrieval and answer quality." action={<Button asChild size="sm" className="max-md:h-10"><Link href="/experiments">Go to experiments</Link></Button>} />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line">
          <table className="w-full text-meta">
            <thead><tr><th className={th}>Experiment</th><th className={th}>Status</th><th className={th}>Succeeded</th><th className={th}>Failed</th><th className={th}>Judged</th><th className={th}>Recall@K</th><th className={th}>MRR</th><th className={th}>Correctness</th></tr></thead>
            <tbody>
              {data.map((e) => {
                const badge = experimentStatus(e.status as Parameters<typeof experimentStatus>[0]);
                return (
                  <tr key={e.id} className="border-t border-line">
                    <td className={td}><Link href={`/experiments/${e.id}/results`} className="break-words text-brand underline">{e.name}</Link></td>
                    <td className={td}><StatusBadge status={badge.status} label={badge.label} /></td>
                    <td className={td}>{e.succeeded}/{e.planned}</td>
                    <td className={td}>{e.failed}</td>
                    <td className={td}>{e.judged}</td>
                    {(["recall_at_k", "mrr", "correctness"] as const).map((k) => <td key={k} className={td} title={value(e, k).title}>{value(e, k).text}</td>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function Overview() {
  const { kbId, kb, status, refetch: refetchKb } = useSelectedKb();
  const { data, error, isPending, refetch } = useQuery<OverviewData, ApiError>({
    queryKey: ["overview", kbId],
    queryFn: () => getOverview(kbId as string),
    enabled: status === "found",
  });

  const header = (
    <PageHeader
      trail={[{ label: "Overview" }]}
      title="Overview"
      subtitle="Ingestion activity of the selected knowledge base"
      actions={<KbSelector />}
    />
  );

  if (status !== "found") {
    return (
      <div className="flex flex-col gap-4">
        {header}
        <EmptyState
          title={status === "loading" ? "Loading..." : status === "error" ? "Could not load the knowledge base" : status === "missing" ? "Knowledge base not found" : "Select a knowledge base"}
          description="Overview numbers belong to a knowledge base. Pick one to see its ingestion."
          action={
            status === "error" ? (
              <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => refetchKb()}>
                Retry
              </Button>
            ) : (
              <Button asChild variant="outline" size="sm" className="max-md:h-10">
                <Link href="/knowledge-bases">
                  <Library aria-hidden="true" />
                  Choose a knowledge base
                </Link>
              </Button>
            )
          }
        />
      </div>
    );
  }

  if (error) return <div className="flex flex-col gap-4">{header}<ErrorState error={error} onRetry={() => refetch()} /></div>;
  if (isPending) {
    return (
      <div className="flex flex-col gap-4">
        {header}
        <div aria-busy="true" className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[0, 1, 2, 3].map((card) => (
            <Skeleton key={card} className="h-16" />
          ))}
        </div>
        <Skeleton className="h-40" />
      </div>
    );
  }

  const experiments = <RecentExperiments />;
  const totalRuns = Object.values(data.runs_by_status).reduce((sum, n) => sum + n, 0);
  return (
    <div className="flex flex-col gap-4">
      {header}
      <section aria-label="Totals" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <MetricCard label="Knowledge bases" value={data.counts.knowledge_bases} />
        <MetricCard label="Documents" value={data.counts.documents} />
        <MetricCard label="Chunks" value={data.counts.chunks} />
        <MetricCard label="Index variants" value={data.counts.index_variants} />
      </section>
      {totalRuns === 0 ? (
        <>
        <EmptyState
          title="No runs yet"
          description={`${kb?.name ?? "This knowledge base"} has no ingestion runs. Upload a document to start one.`}
          action={
            <Button asChild size="sm" className="max-md:h-10">
              <Link href={hrefWithKb("/documents", kbId)}>
                <FileUp aria-hidden="true" />
                Upload a document
              </Link>
            </Button>
          }
        />
        {experiments}
        </>
      ) : (
        <>
          <section aria-label="Runs by status" className="flex flex-wrap gap-2">
            {Object.entries(data.runs_by_status).map(([runStatus, count]) => (
              <StatusBadge key={runStatus} status={runStatus as Status} label={`${statuses[runStatus as Status]?.text ?? runStatus}: ${count}`} />
            ))}
          </section>
          <section aria-label="Recent runs">
            <h2 className="mb-1 text-body font-semibold">Recent runs</h2>
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-meta">
                <thead>
                  <tr>
                    <th className={th}>Document</th>
                    <th className={th}>Status</th>
                    <th className={th}>Started</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_runs.map((run) => (
                    <tr key={run.id} className="border-t border-line">
                      <td className={td}>
                        <Link href={hrefWithKb(`/pipeline?run=${run.id}`, kbId)} className="break-words text-brand underline">
                          {run.filename} v{run.version_number}
                        </Link>
                      </td>
                      <td className={td}>
                        <StatusBadge status={run.status} />
                      </td>
                      <td className={td}>{new Date(run.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          {experiments}
          {data.recent_failures.length > 0 && (
            <section aria-label="Recent failures">
              <h2 className="mb-1 text-body font-semibold">Recent failures</h2>
              <ul className="flex flex-col gap-2">
                {data.recent_failures.map((failure, index) => (
                  <li key={index} className="min-w-0 rounded-lg border border-error/40 bg-card p-3 text-meta">
                    <p className="break-words">
                      <span className="font-semibold text-error">{failure.stage}</span>: {failure.error?.message ?? "unknown error"}
                    </p>
                    {failure.error && (
                      <p className="text-fg-muted">
                        Correlation ID <code className="font-mono text-fg-2">{failure.error.correlation_id}</code>
                      </p>
                    )}
                    <Link href={hrefWithKb(`/pipeline?run=${failure.run_id}&stage=${failure.stage}`, kbId)} className="text-brand underline">
                      Open run
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section aria-label="Stage timings">
            <h2 className="mb-1 text-body font-semibold">Stage timings</h2>
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-meta">
                <thead>
                  <tr>
                    <th className={th}>Stage</th>
                    <th className={th}>Runs</th>
                    <th className={th}>p50</th>
                    <th className={th}>p95</th>
                  </tr>
                </thead>
                <tbody>
                  {data.stage_metrics.map((metric) => (
                    <tr key={metric.stage} className="border-t border-line">
                      <td className={td}>{metric.stage}</td>
                      <td className={td}>{metric.runs}</td>
                      <td className={td}>{formatMs(metric.p50_ms)}</td>
                      <td className={td}>{formatMs(metric.p95_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
