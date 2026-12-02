import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import { formatCost, VARIANT_FIELDS, type ExperimentPlan } from "@/lib/experiments";
import { optionsFor, type Pickers } from "./variants-step";

/** Phase 4: the backend's dry-run plan (variants as expanded there, planned results, calls, cost) and the Create action. */
export function PlanStep({
  plan,
  pickers,
  failure,
  previewing,
  creating,
  onPreview,
  onCreate,
}: {
  plan: ExperimentPlan | null;
  pickers: Pickers;
  failure: ApiError | null;
  previewing: boolean;
  creating: boolean;
  onPreview: () => void;
  onCreate: () => void;
}) {
  const labelOf = (field: (typeof VARIANT_FIELDS)[number], id: string | null) => optionsFor(field, pickers).find((option) => option.id === (id ?? ""))?.label ?? id ?? "none";
  const busy = previewing || creating;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2">
        <Button className="max-md:h-10" variant={plan ? "outline" : "default"} disabled={busy} onClick={onPreview}>Preview plan</Button>
        <Button className="max-md:h-10" disabled={!plan || busy} onClick={onCreate}>Create experiment</Button>
      </div>
      {failure && (
        <div className="flex flex-col gap-1">
          <ErrorState error={failure} onRetry={onPreview} />
          <p className="text-meta text-fg-2"><code className="font-mono">{failure.code}</code>{failure.details ? <> <code className="font-mono break-all">{JSON.stringify(failure.details)}</code></> : null}</p>
        </div>
      )}
      {plan && (
        <>
          <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
            <MetricCard label="Variants" value={plan.variants.length} />
            <MetricCard label="Questions" value={plan.cases} hint={plan.omitted_followups.length ? `${plan.omitted_followups.length} follow-ups omitted` : undefined} />
            <MetricCard label="Planned results" value={plan.planned_results} />
            <MetricCard label="Planned LLM calls" value={plan.planned_llm_calls} hint={`plus ${plan.judge_calls_planned} judge calls later`} />
            <MetricCard label="Estimated cost" value={formatCost(plan.estimated_cost_usd)} hint={plan.estimated_cost_usd === null ? undefined : plan.cost_basis} />
          </div>
          <section aria-label="Variants" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
            <h2 className="text-meta font-bold text-fg">Variants</h2>
            <ul className="flex flex-col gap-1">
              {plan.variants.map((variant) => (
                <li key={variant.position} className="rounded-sm bg-raised px-3 py-1.5 text-meta text-fg-2">
                  <span className="font-semibold text-code-key">{variant.label}</span>
                  {" "}
                  {VARIANT_FIELDS.map((field) => labelOf(field, variant[field])).join(" / ")}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
