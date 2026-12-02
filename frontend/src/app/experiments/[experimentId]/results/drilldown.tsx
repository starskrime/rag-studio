"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { SELECT } from "@/app/evaluations/field";
import { DiffView } from "@/components/diff-view";
import { ErrorState } from "@/components/error-state";
import { EvidenceView } from "@/components/evidence-view";
import { JsonViewer } from "@/components/json-viewer";
import { Markdown } from "@/components/markdown";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { toBoxes } from "@/lib/chat";
import { configDiff, getDrilldown, resultsKeys, type DrillCitation, type DrillVariant, type Drilldown as DrilldownData, type Judgment, type Repetition } from "@/lib/evaluation-results";
import { getSnapshot, type Snapshot } from "@/lib/explorer";
import { diffRows } from "@/lib/prompts";
import { Pill } from "./leaderboard";

const BOX = "min-w-0 rounded-md border border-line bg-panel p-3";
const WELL = "rounded-[4px] bg-canvas";

/** The answer with its citation chips; a chip is valid only when the stored result accepted that source id. */
export function AnswerText({ rep, onOpen }: { rep: Repetition; onOpen: (sourceId: string) => void }) {
  if (rep.answer === null) return <p className="text-meta text-fg-muted">No answer (unavailable: the row did not succeed).</p>;
  const sources = Object.fromEntries(rep.citations.filter((c) => c.valid).map((c) => [c.source_id, { label: c.source_id }]));
  return <Markdown text={rep.answer} streaming={false} sources={sources} activeSource={null} onOpen={onOpen} />;
}

function Judgment({ j, criteria }: { j: Judgment; criteria: string[] }) {
  const parsed = j.output?.parsed;
  return (
    <div className={`${BOX} flex flex-col gap-1.5 text-meta`}>
      <p className="font-bold text-[#e2e8f0]">Judgment <Pill>judge</Pill></p>
      {j.status !== "succeeded" && <p>Status: {j.status}{j.error_code && <> - <code className="font-mono">{j.error_code}</code>: {j.error_message}</>}</p>}
      {j.scores && (["correctness", "faithfulness"] as const).map((f) => (
        <p key={f}>{f}: <b>{j.scores![f].score}/2</b> <Pill>{j.scores![f].source}</Pill></p>
      ))}
      {parsed && (
        <>
          <p className="whitespace-pre-wrap break-words">Rationale: {parsed.rationale}</p>
          <p>Unsupported claims: {parsed.unsupported_claims.length ? parsed.unsupported_claims.join("; ") : "none"}</p>
          <ul aria-label="Criteria met">{criteria.map((c, i) => <li key={i}>{parsed.criteria_met[i] ? "✓" : "○"} {c}<span className="sr-only">{parsed.criteria_met[i] ? " met" : " not met"}</span></li>)}</ul>
          <details><summary className="cursor-pointer">Judge output</summary><div className={WELL}><JsonViewer value={parsed} /></div></details>
        </>
      )}
      <p className="text-fg-muted">Prompt version {j.prompt_version_id}; model {j.returned_model ?? j.requested_model}; usage {j.usage ? JSON.stringify(j.usage) : "unavailable"}</p>
    </div>
  );
}

function Column({ v, rep, setRep, criteria }: { v: DrillVariant; rep: Repetition | undefined; setRep: (n: number) => void; criteria: string[] }) {
  const [open, setOpen] = useState<Extract<DrillCitation, { valid: true }> | null>(null);
  const openSource = (id: string) => setOpen(v.repetitions.flatMap((r) => r.citations).find((c): c is Extract<DrillCitation, { valid: true }> => c.valid && c.source_id === id) ?? null);
  if (!rep) return <div className={BOX}><h3 className="font-bold">{v.label}</h3><p className="text-meta text-fg-muted">No row for this variant (unavailable: not run).</p></div>;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className={BOX}>
        <h3 className="flex flex-wrap items-center gap-2 font-bold text-[#e2e8f0]">
          {v.label}
          {v.repetitions.length > 1 && (
            <select aria-label={`Repetition of ${v.label}`} className={SELECT} value={rep.repetition} onChange={(e) => setRep(Number(e.target.value))}>
              {v.repetitions.map((r) => <option key={r.repetition} value={r.repetition}>Repetition {r.repetition}</option>)}
            </select>
          )}
        </h3>
        {rep.error && (
          <p role="alert" className="mt-1 text-meta text-error">
            Row {rep.status} after attempt {rep.attempt}: <code className="font-mono">{rep.error.code}</code> {rep.error.message}
          </p>
        )}
        <AnswerText rep={rep} onOpen={openSource} />
      </div>
      <div className={BOX}>
        <h4 className="mb-1 text-body font-bold text-[#e2e8f0]">Candidates</h4>
        {rep.candidates.length === 0 ? <p className="text-meta text-fg-muted">No candidates stored.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full border-separate border-spacing-y-1 text-meta">
              <thead><tr className="text-left text-fg-muted"><th scope="col" className="px-2 font-normal">Rank</th><th scope="col" className="px-2 font-normal">Chunk</th><th scope="col" className="px-2 font-normal">Hit</th><th scope="col" className="px-2 font-normal">Match basis</th></tr></thead>
              <tbody>
                {rep.candidates.map((c) => (
                  <tr key={c.rank} className="bg-raised text-[#cbd5e1] [&>td]:px-2 [&>td]:py-1">
                    <td className="font-semibold text-code-key">{c.rank}</td>
                    <td className="font-mono" title={c.chunk_id}>{c.chunk_id.slice(0, 8)}</td>
                    <td title={c.hit === null ? "unavailable (chunk_unavailable)" : undefined}>
                      <span aria-hidden="true" className={c.hit ? "text-[#6ee7b7]" : "text-[#64748b]"}>{c.hit ? "✓" : "○"}</span>
                      <span className="sr-only">{c.hit === null ? "unavailable" : c.hit ? "covers an anchor" : "covers no anchor"}</span>
                    </td>
                    <td>{c.match_basis ?? "none"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <div className={BOX}>
        <h4 className="mb-1 text-body font-bold text-[#e2e8f0]">Citations</h4>
        {rep.citations.length === 0 ? <p className="text-meta text-fg-muted">No citations.</p> : (
          <ul className="flex flex-col gap-1 text-meta">
            {rep.citations.map((c, i) => (
              <li key={i} className="rounded-[3px] bg-raised px-2 py-1">
                {c.valid ? (
                  <button type="button" onClick={() => setOpen(c)} className="text-left underline focus-visible:outline-2 focus-visible:outline-brand">
                    {c.source_id} valid: {c.filename}, page {c.pages.join(", ")}
                  </button>
                ) : <span className="text-error">{c.source_id} invalid ({c.code})</span>}
              </li>
            ))}
          </ul>
        )}
        {open && (open.document_id ? (
          <div className="mt-2 flex flex-col gap-1">
            <EvidenceView key={open.chunk_id} documentId={open.document_id} page={open.pages[0]} boxes={toBoxes({ bbox_frac: open.bbox_frac ?? [] })} boxesUnavailable={!open.bbox_frac} caption={open.filename} />
            <button type="button" className="self-start text-meta underline" onClick={() => setOpen(null)}>Close evidence</button>
          </div>
        ) : <p className="mt-2 text-meta text-fg-muted">The source document is unavailable.</p>)}
      </div>
      {rep.judgments.length === 0 && <p className="text-meta text-fg-muted">Not judged yet.</p>}
      {rep.judgments.map((j) => <Judgment key={j.id} j={j} criteria={criteria} />)}
    </div>
  );
}

type Canon = { config: { effective: unknown }; prompts: { answer: { template: { system: string; user: string }; hash: string } } };
const canon = (s: Snapshot | undefined) => s?.canonical as Canon | undefined;

export function Drilldown({ experimentId, caseId }: { experimentId: string; caseId: string }) {
  const { data, error, refetch } = useQuery<DrilldownData, ApiError>({ queryKey: resultsKeys.drilldown(experimentId, caseId), queryFn: () => getDrilldown(experimentId, caseId) });
  const [pick, setPick] = useState<[number, number]>([0, 1]);
  const [reps, setReps] = useState<[number, number]>([1, 1]);
  const chosen = data ? [data.variants[pick[0]], data.variants[pick[1]]] : [];
  // ingestion, retrieval and generation snapshots of each side: the answer prompt text and the effective config live there
  const snaps = useQueries({
    queries: chosen.flatMap((v) => (v ? [v.snapshot_ids.ingestion, v.snapshot_ids.retrieval, v.snapshot_ids.generation] : [])).map((id) => ({ queryKey: ["snapshot", id], queryFn: () => getSnapshot(id) })),
  });
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <Skeleton aria-busy="true" aria-label="Loading question" className="h-64" />;
  const { case: c } = data;
  const [a, b] = chosen as [DrillVariant, DrillVariant | undefined];
  const repOf = (v: DrillVariant | undefined, n: number) => v?.repetitions.find((r) => r.repetition === n) ?? v?.repetitions[0];
  const [ra, rb] = [repOf(a, reps[0]), repOf(b, reps[1])];
  const snapsReady = snaps.length === 6 && snaps.every((s) => s.data);
  const snapError = snaps.find((s) => s.error);
  const [aGen, bGen] = [canon(snaps[2]?.data), canon(snaps[5]?.data)];
  const diff = snapsReady ? configDiff({ ingestion: canon(snaps[0].data)!.config.effective, retrieval: canon(snaps[1].data)!.config.effective, generation: aGen!.config.effective }, { ingestion: canon(snaps[3].data)!.config.effective, retrieval: canon(snaps[4].data)!.config.effective, generation: bGen!.config.effective }) : [];
  const promptText = (s: Canon) => `${s.prompts.answer.template.system}\n\n${s.prompts.answer.template.user}`;

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <section aria-label="Question" className={BOX}>
        <h2 className="text-body font-bold text-[#e2e8f0]">{c.question}</h2>
        <p className="text-meta text-fg-muted">{c.case_id}; {c.modality}; {c.category}; {c.answerable ? "answerable" : "unanswerable"}</p>
        <p className="mt-1 whitespace-pre-wrap break-words text-meta">Expected answer: {c.expected_answer || "none"}</p>
        <ul className="list-disc pl-5 text-meta">{c.answer_criteria.map((x, i) => <li key={i}>{x}</li>)}</ul>
        <p className="text-meta text-fg-muted">Anchors: {c.evidence_anchors.length ? c.evidence_anchors.map((x) => `page ${String(x.page)}`).join(", ") : "none"}</p>
      </section>
      <div className="flex flex-wrap gap-3">
        {([0, 1] as const).map((side) => (
          <label key={side} className="flex flex-col gap-1 text-meta text-fg-2">
            {side === 0 ? "Left variant" : "Right variant"}
            <select className={SELECT} value={pick[side]} onChange={(e) => setPick((p) => (side === 0 ? [Number(e.target.value), p[1]] : [p[0], Number(e.target.value)]))}>
              {data.variants.map((v, i) => <option key={v.variant_id} value={i}>{v.label}</option>)}
            </select>
          </label>
        ))}
      </div>
      <div className="grid min-w-0 gap-3 md:grid-cols-2">
        <Column v={a} rep={ra} setRep={(n) => setReps((r) => [n, r[1]])} criteria={c.answer_criteria} />
        {b ? <Column v={b} rep={rb} setRep={(n) => setReps((r) => [r[0], n])} criteria={c.answer_criteria} /> : <p className="text-meta text-fg-muted">Only one variant ran for this question.</p>}
      </div>
      {b && ra && rb && (
        <section aria-label="Comparison" className="flex flex-col gap-3">
          <h3 className="text-body font-bold text-[#e2e8f0]">Answer diff</h3>
          {ra.answer === null || rb.answer === null ? <p className="text-meta text-fg-muted">A diff needs an answer on both sides (unavailable).</p> : <div className="overflow-x-auto"><DiffView rows={diffRows(ra.answer, rb.answer)} labels={[a.label, b.label]} /></div>}
          <h3 className="text-body font-bold text-[#e2e8f0]">Answer prompt diff</h3>
          {snapError?.error ? <ErrorState error={snapError.error as ApiError} onRetry={() => snaps.forEach((q) => void (q.error && q.refetch()))} /> : !snapsReady ? <Skeleton aria-busy="true" aria-label="Loading prompts" className="h-16" /> : aGen!.prompts.answer.hash === bGen!.prompts.answer.hash ? <p className="text-meta text-fg-muted">Same answer prompt version content.</p> : <div className="overflow-x-auto"><DiffView rows={diffRows(promptText(aGen!), promptText(bGen!))} labels={[a.label, b.label]} /></div>}
          <h3 className="text-body font-bold text-[#e2e8f0]">Config diff</h3>
          {snapError?.error ? <ErrorState error={snapError.error as ApiError} onRetry={() => snaps.forEach((q) => void (q.error && q.refetch()))} /> : !snapsReady ? <Skeleton aria-busy="true" aria-label="Loading config" className="h-16" /> : diff.length === 0 ? <p className="text-meta text-fg-muted">No differences in the ingestion, retrieval and generation settings.</p> : (
            <div className={WELL}><JsonViewer value={Object.fromEntries(diff.map((d) => [d.key, { left: d.before ?? "(absent)", right: d.after ?? "(absent)" }]))} /></div>
          )}
        </section>
      )}
    </div>
  );
}
