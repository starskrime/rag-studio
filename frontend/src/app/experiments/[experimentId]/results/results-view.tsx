"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import { SELECT } from "@/app/evaluations/field";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { experimentKeys, experimentStatus, getExperiment, TERMINAL_STATUSES, type ExperimentDetail } from "@/lib/experiments";
import { exportUrl, FILTER_KEYS, formatMetric, getAggregate, resultsKeys, runJudge, sortVariants, type AggregateResponse, type Filters } from "@/lib/evaluation-results";
import { useState } from "react";
import { ResultsFilters } from "./filters";
import { Leaderboard } from "./leaderboard";
import { MetricChart } from "./metric-chart";

export function ResultsView() {
  const { experimentId } = useParams<{ experimentId: string }>();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const [format, setFormat] = useState("csv");
  const [level, setLevel] = useState("aggregate");
  const filters: Filters = Object.fromEntries(FILTER_KEYS.flatMap((k) => (params.get(k) ? [[k, params.get(k)!]] : [])));
  const sortKey = params.get("sort") ?? "";
  const order = params.get("order") === "desc" ? "desc" : "asc";
  const [announcement, setAnnouncement] = useState("");

  const setParam = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) if (v) next.set(k, v); else next.delete(k);
    router.replace(`${pathname}?${next}`);
  };

  const detail = useQuery<ExperimentDetail, ApiError>({ queryKey: experimentKeys.detail(experimentId), queryFn: () => getExperiment(experimentId) });
  const terminal = !!detail.data && TERMINAL_STATUSES.includes(detail.data.status);
  const aggregate = useQuery<AggregateResponse, ApiError>({
    queryKey: resultsKeys.aggregate(experimentId, filters),
    queryFn: () => getAggregate(experimentId, filters),
    enabled: terminal,
    refetchInterval: (query) => (query.state.data && query.state.data.judge.pending + query.state.data.judge.running > 0 ? 3000 : false),
  });
  const judge = useMutation<unknown, ApiError>({
    mutationFn: () => runJudge(experimentId),
    onSuccess: () => { setAnnouncement("Judge started"); void queryClient.invalidateQueries({ queryKey: ["experiments", "aggregate", experimentId] }); },
  });

  const trail = [{ label: "Experiments", href: "/experiments" }, { label: detail.data?.name ?? "Experiment", href: `/experiments/${experimentId}` }, { label: "Results" }];
  const failure = detail.error ?? aggregate.error;
  if (failure && !detail.data) return <ErrorState error={failure} onRetry={() => void detail.refetch()} />;
  if (!detail.data) return <Skeleton aria-busy="true" aria-label="Loading results" className="h-64" />;
  const exp = detail.data;
  const badge = experimentStatus(exp.status);
  const data = aggregate.data;
  const j = data?.judge;
  const judging = !!j && j.pending + j.running > 0;
  const variants = data ? (sortKey ? sortVariants(data.variants, sortKey, order) : data.variants) : [];
  const judgeReason = !terminal ? "The experiment has not finished" : judging ? "The judge is running" : null;
  const queryCost = data && formatMetric(
    { value: data.variants.every((v) => v.metrics.cost.query.value !== null) ? data.variants.reduce((s, v) => s + v.metrics.cost.query.value!, 0) : null, n: 0, denominator: 0, kind: "deterministic", unavailable_reason: "rows_missing_cost" },
    "usd",
  );
  const cases = data?.variants[0] ? data.variants[0].counts.planned / exp.repetitions : null;
  const fake = j?.model.startsWith("fake");

  return (
    <div className="flex flex-col gap-4">
      <StatusAnnouncer message={announcement || (judging ? `Judging: ${j.succeeded + j.failed} of ${j.planned} done` : "")} />
      <PageHeader
        trail={trail}
        title={exp.name}
        subtitle="Metrics are computed from stored results; judge scores are a model's opinion, labelled as such."
        actions={
          <>
            <StatusBadge status={badge.status} label={badge.label} />
            <Button className="max-md:h-10" disabled={!!judgeReason || judge.isPending} title={judgeReason ?? undefined} onClick={() => judge.mutate()}>
              {j && j.failed > 0 ? "Retry failed judgments" : "Run judge"}
            </Button>
            <select aria-label="Export format" className={SELECT} value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="csv">CSV</option><option value="json">JSON</option><option value="markdown">Markdown</option>
            </select>
            <select aria-label="Export level" className={SELECT} value={level} onChange={(e) => setLevel(e.target.value)}>
              <option value="aggregate">Aggregate</option><option value="cases">Cases</option>
            </select>
            <Button asChild variant="outline" className="max-md:h-10"><a href={exportUrl(experimentId, format, level)} download>Export</a></Button>
          </>
        }
      />
      {judge.error && <ErrorState error={judge.error} onRetry={() => judge.mutate()} />}
      {fake && <p role="status" className="rounded-md border border-warning px-3 py-2 text-warning">Fake provider: model ids start with fake; these numbers are not measurements of a real model.</p>}
      {!terminal ? (
        <EmptyState title="No finished experiment yet" description={`This experiment is ${badge.label.toLowerCase()}; metrics appear when it finishes.`} action={<Button asChild variant="outline"><Link href="/experiments">Back to experiments</Link></Button>} />
      ) : aggregate.error && !data ? (
        <ErrorState error={aggregate.error} onRetry={() => void aggregate.refetch()} />
      ) : !data ? (
        <Skeleton aria-busy="true" aria-label="Loading metrics" className="h-64" />
      ) : (
        <>
          <ResultsFilters filters={filters} variants={exp.variants} onChange={(k, v) => setParam({ [k]: v })} />
          <div className="grid grid-cols-2 gap-2.5 md:grid-cols-5">
            <MetricCard label="Variants" value={data.variants.length} />
            <MetricCard label="Cases" value={cases ?? "unavailable"} />
            <MetricCard label="Judged" value={`${j!.succeeded}/${j!.planned}`} hint={judging ? "judging" : undefined} />
            <MetricCard label="Failed rows" value={data.variants.reduce((s, v) => s + v.counts.failed, 0)} />
            <MetricCard label="Query cost" value={queryCost!.text} hint={queryCost!.title} />
          </div>
          {data.variants.length === 0 ? (
            <EmptyState title="No variants match these filters" description="Clear a filter to see the variants again." />
          ) : (
            <>
              <section aria-labelledby="board-title" className="flex min-w-0 flex-col gap-2 rounded-md border border-line bg-panel p-3">
                <h2 id="board-title" className="text-body font-bold text-[#e2e8f0]">Leaderboard</h2>
                <Leaderboard
                  variants={variants}
                  sortKey={sortKey}
                  order={order}
                  onSort={(key) => {
                    const next = sortKey === key && order === "asc" ? "desc" : "asc";
                    setParam({ sort: key, order: next });
                    setAnnouncement(`Sorted by ${key.replaceAll("_", " ")}, ${next === "asc" ? "ascending" : "descending"}`);
                  }}
                />
              </section>
              <MetricChart variants={variants} initialKey={sortKey || "recall_at_k"} />
            </>
          )}
          <footer className="flex flex-col gap-1 text-meta text-fg-muted">
            <p>
              Methodology: metrics_version {data.methodology.metrics_version}; evidence_min_bbox_overlap {data.methodology.evidence_min_bbox_overlap}; low_n below {data.methodology.low_n} rows; K list {data.methodology.ks.join(", ")} (K for Recall@K is each variant&apos;s top_k).
            </p>
            <p>Judge: {j!.model}, prompt version {j!.prompt.version_id}. The judge sees evidence text and table HTML only, not images. Deterministic, judge and human metrics are never merged.</p>
          </footer>
        </>
      )}
    </div>
  );
}
