import { MetricCard } from "@/components/metric-card";
import { StageTimeline } from "@/components/stage-timeline";
import { StatusBadge, type Status } from "@/components/status-badge";
import { formatCost, type Counts, type ExperimentDetail } from "@/lib/experiments";

function variantStatus(counts: Counts, total: number): Status {
  if (counts.running > 0) return "running";
  if (counts.succeeded === total) return "completed";
  if (counts.failed > 0) return "failed";
  return counts.cancelled > 0 ? "cancelled" : "pending";
}

/** Counts, bar, one tile per variant and the run history, all from the API detail (live events only update it). */
export function ProgressTab({ detail, onOpenVariant }: { detail: ExperimentDetail; onOpenVariant: (id: string) => void }) {
  const { counts, planned, budget } = detail;
  const perVariant = detail.variants.length === 0 ? 0 : planned / detail.variants.length;
  const labelOf = (id: string) => detail.variants.find((variant) => variant.id === id)?.label ?? id;
  const share = (n: number) => `${planned === 0 ? 0 : (n / planned) * 100}%`;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
        <MetricCard label="Planned" value={planned} />
        <MetricCard label="Succeeded" value={counts.succeeded} />
        <MetricCard label="Failed" value={counts.failed} />
        <MetricCard label="Running" value={counts.running} />
        <MetricCard label="Pending" value={counts.pending} />
        <MetricCard label="Cancelled" value={counts.cancelled} />
        <MetricCard label="LLM calls" value={budget.llm_calls} hint={`of ${budget.max_llm_calls} allowed`} />
        <MetricCard label="Cost" value={formatCost(detail.cost_so_far)} hint={budget.cost_ceiling_usd === null ? undefined : `ceiling ${formatCost(budget.cost_ceiling_usd)}`} />
      </div>
      <section aria-label="Progress" className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
        <h2 className="text-meta font-bold text-fg">Progress</h2>
        <div role="progressbar" aria-label="Succeeded results" aria-valuemin={0} aria-valuemax={planned} aria-valuenow={counts.succeeded} className="flex h-2 overflow-hidden rounded-full bg-raised">
          <div className="bg-success" style={{ width: share(counts.succeeded) }} />
          <div className="bg-error" style={{ width: share(counts.failed) }} />
        </div>
        <p className="text-meta text-fg-2">{counts.succeeded} of {planned} succeeded</p>
      </section>
      <section aria-label="Variants" className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
        <h2 className="text-meta font-bold text-fg">Variants</h2>
        <StageTimeline
          stages={detail.variants.map((variant) => ({ id: variant.id, label: variant.label, status: variantStatus(variant.counts, perVariant), line: `${variant.counts.succeeded}/${perVariant}` }))}
          onSelect={onOpenVariant}
        />
      </section>
      <section aria-label="Execution history" className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
        <h2 className="text-meta font-bold text-fg">Execution history</h2>
        {detail.evaluation_runs.length === 0 ? (
          <p className="text-fg-2">Nothing has run yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-md border-separate border-spacing-y-1 text-left text-meta">
              <thead className="text-fg-muted">
                <tr>
                  <th className="px-3 font-medium">Variant</th>
                  <th className="px-3 text-right font-medium">Rep</th>
                  <th className="px-3 font-medium">Status</th>
                  <th className="px-3 text-right font-medium">Succeeded</th>
                  <th className="px-3 text-right font-medium">Failed</th>
                </tr>
              </thead>
              <tbody>
                {detail.evaluation_runs.map((run) => (
                  <tr key={run.id} className="bg-raised text-fg-2">
                    <td className="rounded-l-sm px-3 py-1.5">{labelOf(run.experiment_variant_id)}</td>
                    <td className="px-3 text-right">{run.repetition}</td>
                    <td className="px-3">{run.status}</td>
                    <td className="px-3 text-right">{run.counts.succeeded}</td>
                    <td className="rounded-r-sm px-3 text-right">{run.counts.failed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {detail.failed_results.length > 0 && (
        <section aria-label="Failed rows" className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
          <h2 className="text-meta font-bold text-fg">Failed rows</h2>
          <ul className="flex flex-col gap-1">
            {detail.failed_results.map((row) => (
              <li key={`${row.experiment_variant_id}-${row.repetition}-${row.case_id}`} className="rounded-sm bg-raised px-3 py-1.5 text-meta text-fg-2">
                <StatusBadge status="failed" label={row.error_code ?? "failed"} /> {labelOf(row.experiment_variant_id)} - rep {row.repetition} - {row.case_id} - attempt {row.attempt}
                {row.error_message && <span className="block text-fg-muted">{row.error_message}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
