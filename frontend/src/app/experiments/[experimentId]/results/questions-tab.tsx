"use client";

import { useQuery } from "@tanstack/react-query";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { SplitPane } from "@/components/split-pane";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
import type { ApiError } from "@/lib/api";
import { formatMetric, getCases, resultsKeys, type CasePage, type Filters } from "@/lib/evaluation-results";
import { cn } from "@/lib/utils";
import { Drilldown } from "./drilldown";

const PAGE_SIZE = 20;
const ratio = (value: number | null) => formatMetric({ value, n: 0, denominator: 0, kind: "deterministic", unavailable_reason: "no_applicable_cases" }, "ratio");

type Props = { experimentId: string; filters: Filters; variants: { variant_id: string; label: string }[]; page: number; caseId: string | null; onPage: (page: number) => void; onCase: (caseId: string | null) => void };

export function QuestionsTab({ experimentId, filters, variants, page, caseId, onPage, onCase }: Props) {
  const wide = useMediaQuery(WIDE_QUERY);
  const { data, error, refetch } = useQuery<CasePage, ApiError>({ queryKey: resultsKeys.cases(experimentId, filters, page, PAGE_SIZE), queryFn: () => getCases(experimentId, filters, page, PAGE_SIZE) });
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <Skeleton role="status" aria-busy="true" aria-label="Loading questions" className="h-64" />;
  if (data.items.length === 0) return <EmptyState title="No questions match these filters" description="Clear a filter to see the questions again." />;

  const grid = (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-y-1 text-meta">
          <caption className="sr-only">Questions with one result group per variant. Select a question to open its comparison.</caption>
          <thead>
            <tr className="text-left text-fg-muted">
              <th rowSpan={2} scope="col" className="px-2 font-normal">Question</th>
              {variants.map((v) => <th key={v.variant_id} colSpan={4} scope="colgroup" className="px-2 font-normal">{v.label}</th>)}
            </tr>
            <tr className="text-left text-fg-muted">
              {variants.flatMap((v) => ["Recall", "Correct", "Abstained", "Failed"].map((h) => <th key={`${v.variant_id}${h}`} scope="col" className="px-2 font-normal">{h}</th>))}
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <tr key={row.case_id} className={cn("text-fg-2 [&>td]:px-2 [&>td]:py-1.5", row.case_id === caseId ? "bg-nav-active" : "bg-raised")}>
                <th scope="row" className="min-w-48 px-2 py-1.5 text-left font-normal">
                  <button type="button" aria-current={row.case_id === caseId} onClick={() => onCase(row.case_id)} className="text-left font-semibold text-code-key underline focus-visible:outline-2 focus-visible:outline-brand">{row.question}</button>
                  <span className="block text-fg-muted">{row.modality}; {row.category}{!row.answerable && "; unanswerable"}</span>
                </th>
                {variants.flatMap((v) => {
                  const c = row.cells.find((x) => x.variant_id === v.variant_id);
                  if (!c) return [0, 1, 2, 3].map((i) => <td key={`${v.variant_id}${i}`}>unavailable</td>);
                  const r = ratio(c.recall_at_k);
                  const k = ratio(c.correctness);
                  return [
                    <td key={`${v.variant_id}r`} title={r.title}>{r.text}</td>,
                    <td key={`${v.variant_id}c`} title={k.title}>{k.text}{c.correctness !== null && <span className="ml-1 text-fg-muted">judge</span>}</td>,
                    <td key={`${v.variant_id}a`}>{c.abstained === null ? "unavailable" : c.abstained ? "yes" : "no"}</td>,
                    <td key={`${v.variant_id}f`} className={c.failed ? "text-error" : undefined}>{c.failed}</td>,
                  ];
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager offset={(page - 1) * PAGE_SIZE} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={(offset) => onPage(offset / PAGE_SIZE + 1)} />
    </div>
  );
  const detail = caseId ? <Drilldown key={caseId} experimentId={experimentId} caseId={caseId} /> : <p className="text-meta text-fg-muted">Select a question to compare the variants side by side.</p>;
  return wide ? (
    <SplitPane left={grid} right={detail} tabLabels={["Questions", "Comparison"]} />
  ) : (
    <>
      {grid}
      <Sheet open={!!caseId} onOpenChange={(open) => !open && onCase(null)}>
        <SheetContent className="w-full overflow-y-auto p-4 sm:max-w-3xl">
          <SheetHeader className="p-0">
            <SheetTitle>Question comparison</SheetTitle>
            <SheetDescription>Answers, retrieval, citations and judgments of two variants.</SheetDescription>
          </SheetHeader>
          {detail}
        </SheetContent>
      </Sheet>
    </>
  );
}
