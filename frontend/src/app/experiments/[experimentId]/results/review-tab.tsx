"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { getCases, getDrilldown, postReview, resultsKeys, reviewPayload, shownLabel, type CasePage, type Drilldown as DrilldownData, type Judgment, type Repetition, type ReviewDraft } from "@/lib/evaluation-results";
import { AnswerText } from "./drilldown";
import { Pill } from "./leaderboard";

const SCALES = {
  correctness: ["wrong", "partial", "correct"],
  faithfulness: ["unsupported", "mostly supported", "fully supported"],
} as const;

function ReviewForm({ experimentId, caseId, judgment, onSaved }: { experimentId: string; caseId: string; judgment: Judgment; onSaved: () => void }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<ReviewDraft>({ note: "" });
  const payload = reviewPayload(draft);
  const save = useMutation<unknown, ApiError>({
    mutationFn: () => postReview(judgment.id, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: resultsKeys.drilldown(experimentId, caseId) });
      await queryClient.invalidateQueries({ queryKey: ["experiments", "aggregate", experimentId] });
      setDraft({ note: "" });
      onSaved();
    },
  });
  return (
    <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      {(["correctness", "faithfulness"] as const).map((field) => (
        <fieldset key={field} className="flex flex-col gap-1 text-meta">
          <legend className="font-bold text-[#e2e8f0]">{field}: now {judgment.scores![field].score}/2 <Pill>{judgment.scores![field].source}</Pill></legend>
          <div className="flex flex-wrap gap-3">
            {SCALES[field].map((label, score) => (
              <label key={score} className="flex items-center gap-1.5 max-md:min-h-10">
                <input type="radio" name={field} checked={draft[field] === score} onChange={() => setDraft({ ...draft, [field]: score })} className="accent-brand" />
                {score} {label}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <label className="flex flex-col gap-1 text-meta text-fg-2">
        Note (optional)
        <Textarea maxLength={2000} value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} />
      </label>
      {save.error && <ErrorState error={save.error} onRetry={() => save.mutate()} />}
      <Button type="submit" className="self-start max-md:h-10" disabled={Object.keys(payload).length === 0 || save.isPending}>Save review</Button>
    </form>
  );
}

export function ReviewTab({ experimentId }: { experimentId: string }) {
  const [reveal, setReveal] = useState(false);
  const [pos, setPos] = useState<{ c: number; j: number | "last" }>({ c: 0, j: 0 });
  const [saved, setSaved] = useState("");
  const cases = useQuery<CasePage, ApiError>({ queryKey: resultsKeys.cases(experimentId, {}, 1, 200), queryFn: () => getCases(experimentId, {}, 1, 200) });
  const caseId = cases.data?.items[pos.c]?.case_id;
  const drill = useQuery<DrilldownData, ApiError>({ queryKey: resultsKeys.drilldown(experimentId, caseId ?? ""), queryFn: () => getDrilldown(experimentId, caseId!), enabled: !!caseId });
  if (cases.error) return <ErrorState error={cases.error} onRetry={() => void cases.refetch()} />;
  if (drill.error) return <ErrorState error={drill.error} onRetry={() => void drill.refetch()} />;
  if (!cases.data || (caseId && !drill.data)) return <Skeleton aria-busy="true" aria-label="Loading review" className="h-64" />;
  if (!caseId) return <EmptyState title="No questions to review" description="This experiment has no questions under the current dataset version." />;

  // Variants in blind-label order, so the reviewer cannot read the configuration order off the list.
  const items = [...drill.data!.variants].sort((a, b) => a.blind_label.localeCompare(b.blind_label)).flatMap((v) =>
    v.repetitions.flatMap((r) => r.judgments.filter((j) => j.status === "succeeded").map((j) => ({ v, r, j }))),
  );
  const index = pos.j === "last" ? items.length - 1 : pos.j;
  const item = items[index] as { v: (typeof items)[number]["v"]; r: Repetition; j: Judgment } | undefined;
  const last = cases.data.items.length - 1;
  const step = (dir: 1 | -1) => {
    if (dir === 1 && index + 1 < items.length) setPos({ ...pos, j: index + 1 });
    else if (dir === 1 && pos.c < last) setPos({ c: pos.c + 1, j: 0 });
    else if (dir === -1 && index > 0) setPos({ ...pos, j: index - 1 });
    else if (dir === -1 && pos.c > 0) setPos({ c: pos.c - 1, j: "last" });
  };

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <StatusAnnouncer message={saved} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" className="max-md:h-10" disabled={pos.c === 0 && index <= 0} onClick={() => step(-1)}>Previous</Button>
        <Button variant="outline" className="max-md:h-10" disabled={pos.c === last && index + 1 >= items.length} onClick={() => step(1)}>Next</Button>
        <span className="text-meta text-fg-muted">Question {pos.c + 1} of {cases.data.total}{items.length > 0 && `; judgment ${index + 1} of ${items.length}`}</span>
        <Button variant="outline" className="max-md:h-10" aria-pressed={reveal} onClick={() => setReveal(!reveal)}>{reveal ? "Hide labels" : "Reveal"}</Button>
      </div>
      <p className="text-body font-bold text-[#e2e8f0]">{drill.data!.case.question}</p>
      {!item ? (
        <p className="text-meta text-fg-muted">No judged answer for this question (unavailable: run the judge, or the rows failed). Use Next to continue.</p>
      ) : (
        <div className="grid min-w-0 gap-3 lg:grid-cols-2">
          <section aria-label="Answer and judge output" className="flex min-w-0 flex-col gap-2 rounded-md border border-line bg-panel p-3">
            <h3 className="font-bold text-[#e2e8f0]">{shownLabel(item.v, reveal)}, repetition {item.r.repetition}</h3>
            <AnswerText rep={item.r} onOpen={() => {}} />
            <h4 className="text-meta font-bold">Judge output <Pill>judge</Pill></h4>
            <div className="rounded-[4px] bg-canvas"><JsonViewer value={item.j.output?.parsed} /></div>
          </section>
          <section aria-label="Your review" className="flex min-w-0 flex-col gap-3 rounded-md border border-line bg-panel p-3">
            <ReviewForm key={item.j.id} experimentId={experimentId} caseId={caseId} judgment={item.j} onSaved={() => setSaved("Review saved")} />
            <h4 className="text-meta font-bold">Review history</h4>
            {item.j.reviews.length === 0 ? <p className="text-meta text-fg-muted">No reviews yet; the scores above are the judge&apos;s.</p> : (
              <ul className="flex flex-col gap-1 text-meta">
                {item.j.reviews.map((r) => (
                  <li key={r.id} className="rounded-[3px] bg-raised px-2 py-1"><Pill>human</Pill> {new Date(r.created_at).toLocaleString()}: correctness {r.correctness ?? "unchanged"}, faithfulness {r.faithfulness ?? "unchanged"}{r.note && `; ${r.note}`}</li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
