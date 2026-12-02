"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ErrorState } from "@/components/error-state";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import { runJudge, type AggregateResponse } from "@/lib/evaluation-results";
import { cn } from "@/lib/utils";

/** Variant tile geometry of the SVG (88x48 rx5): done, running and waiting fills, borders and marks. */
const TILE = {
  done: { box: "border-[#347b64] bg-[#163c33]", mark: "✓", markColor: "text-[#6ee7b7]", text: "all judged" },
  running: { box: "border-brand bg-[#173a53]", mark: "◉", markColor: "text-[#7dd3fc]", text: "judging" },
  waiting: { box: "border-line bg-[#202b3a]", mark: "○", markColor: "text-[#64748b]", text: "not judged" },
} as const;

export function JudgeControls({ experimentId, data, terminal, hideVariants }: { experimentId: string; data: AggregateResponse | undefined; terminal: boolean; /** The Review tab is blind: variant names stay off the page. */ hideVariants: boolean }) {
  const queryClient = useQueryClient();
  const start = useMutation<unknown, ApiError>({
    mutationFn: () => runJudge(experimentId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["experiments", "aggregate", experimentId] }),
  });
  const j = data?.judge;
  const judging = !!j && j.pending + j.running > 0;
  const reason = !terminal ? "The experiment has not finished" : judging ? "The judge is running" : null;
  const done = j ? j.succeeded + j.failed : 0;

  return (
    <section aria-label="Judge" className="flex flex-col gap-2">
      <StatusAnnouncer message={judging ? `Judging: ${done} of ${j.planned} done` : start.isSuccess ? "Judge finished or started" : ""} />
      <div className="flex flex-wrap items-center gap-2">
        <Button className="max-md:h-10" disabled={!!reason || start.isPending} onClick={() => start.mutate()}>
          {j && j.failed > 0 ? "Retry failed judgments" : "Run judge"}
        </Button>
        {reason && <span className="text-meta text-fg-muted">{reason}</span>}
        {judging && <span className="inline-flex h-6 w-[98px] items-center justify-center rounded-[5px] bg-[#173e36] text-meta text-[#6ee7b7]">● Processing</span>}
        {j && <span className="text-meta text-fg-2">{done}/{j.planned} judged{j.failed > 0 && `, ${j.failed} failed`}{j.stopped_reason && `; stopped: ${j.stopped_reason}`}</span>}
      </div>
      {start.error && <ErrorState error={start.error} onRetry={() => start.mutate()} />}
      {data && !hideVariants && (
        <ul className="flex flex-wrap gap-2" aria-label="Judge progress per variant">
          {data.variants.map((v) => {
            const m = v.metrics.judge.correctness;
            const state = m.denominator > 0 && m.n === m.denominator ? "done" : judging ? "running" : "waiting";
            const t = TILE[state];
            return (
              <li key={v.variant_id} className={cn("flex h-12 w-[88px] min-w-[88px] flex-col items-center justify-center rounded-[5px] border text-center", t.box)}>
                <span aria-hidden="true" className={cn("text-body", t.markColor)}>{t.mark}</span>
                <span className="max-w-full truncate px-1 text-meta text-[#dbe5ef]" title={`${v.label}: ${t.text} (${m.n}/${m.denominator})`}>{v.label}</span>
                <span className="sr-only">{t.text}, {m.n} of {m.denominator}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
