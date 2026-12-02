import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { SplitPane } from "@/components/split-pane";
import { StatusBadge } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { experimentKeys, getResults, RESULT_BADGE, RESULT_STATUSES, type ExperimentDetail, type ResultRow } from "@/lib/experiments";
import type { Page } from "@/lib/prompts";
import { ResultDetail } from "./result-detail";

const PAGE_SIZE = 50;
const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";

/** Per-question rows filtered by variant and status, paged by the API; the selected row opens beside the table. */
export function ResultsTab({ detail, variantId, onVariant }: { detail: ExperimentDetail; variantId: string; onVariant: (id: string) => void }) {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const { data, error, isPending, refetch } = useQuery<Page<ResultRow>, ApiError>({
    queryKey: [...experimentKeys.results(detail.id), { variantId, status, offset }],
    queryFn: () => getResults(detail.id, { variantId, status, limit: PAGE_SIZE, offset }),
    placeholderData: keepPreviousData,
  });
  const labelOf = (id: string) => detail.variants.find((variant) => variant.id === id)?.label ?? id;
  const selected = data?.items.find((row) => row.id === selectedId) ?? null;

  const table = (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <select aria-label="Filter by variant" className={SELECT} value={variantId} onChange={(event) => { onVariant(event.target.value); setOffset(0); }}>
          <option value="">All variants</option>
          {detail.variants.map((variant) => (
            <option key={variant.id} value={variant.id}>{variant.label}</option>
          ))}
        </select>
        <select aria-label="Filter by status" className={SELECT} value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
          <option value="">All statuses</option>
          {RESULT_STATUSES.map((value) => (
            <option key={value} value={value}>{value}</option>
          ))}
        </select>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <Skeleton role="status" aria-busy="true" aria-label="Loading results" className="h-40" />
      ) : data.items.length === 0 ? (
        <EmptyState title="No results" description={status || variantId ? "No result matches these filters." : "Results appear once the experiment runs."} />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-md border-separate border-spacing-y-1 text-left text-meta">
              <thead className="text-fg-muted">
                <tr>
                  <th className="px-3 font-medium">Variant</th>
                  <th className="px-3 text-right font-medium">Rep</th>
                  <th className="px-3 font-medium">Question</th>
                  <th className="px-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr key={row.id} aria-selected={row.id === selectedId} className="bg-raised text-fg-2 aria-selected:outline aria-selected:outline-brand">
                    <td className="rounded-l-sm px-3 py-1.5">
                      <button type="button" className="font-semibold text-code-key hover:underline max-md:min-h-10" onClick={() => setSelectedId(row.id)}>{labelOf(row.experiment_variant_id)}</button>
                    </td>
                    <td className="px-3 text-right">{row.repetition}</td>
                    <td className="max-w-56 truncate px-3" title={row.question_sent ?? row.case_id}>{row.question_sent ?? row.case_id}</td>
                    <td className="rounded-r-sm px-3"><StatusBadge status={RESULT_BADGE[row.status]} label={row.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.total > PAGE_SIZE && <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />}
        </>
      )}
    </div>
  );

  return (
    <section aria-label="Results" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <h2 className="text-meta font-bold text-fg">Results</h2>
      <SplitPane left={table} right={<ResultDetail row={selected} variantLabel={selected ? labelOf(selected.experiment_variant_id) : ""} />} tabLabels={["Questions", "Detail"]} showRight={!!selected} />
    </section>
  );
}
