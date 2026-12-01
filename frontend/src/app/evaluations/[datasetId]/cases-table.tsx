"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { Pager } from "@/components/pager";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DIFFICULTIES, MODALITIES, type EvalCase } from "@/lib/evaluation-datasets";
import { cn } from "@/lib/utils";
import { Field, SELECT } from "../field";

const PAGE_SIZE = 25;
const ANSWERABLE = [
  ["all", "All"],
  ["yes", "Answerable"],
  ["no", "Unanswerable"],
] as const;

/** Filterable, paged list of the draft's cases; the selected row carries a `>` and aria-current, not only a colour. */
export function CasesTable({
  cases,
  selectedId,
  invalid,
  onSelect,
  onAdd,
}: {
  cases: EvalCase[];
  selectedId: string | null;
  /** Case ids the last save rejected. */
  invalid: Set<string>;
  onSelect: (caseId: string) => void;
  /** Absent when the version is read only. */
  onAdd?: () => void;
}) {
  const [text, setText] = useState("");
  const [modality, setModality] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [answerable, setAnswerable] = useState<(typeof ANSWERABLE)[number][0]>("all");
  const [offset, setOffset] = useState(0);

  const needle = text.trim().toLowerCase();
  const shown = cases.filter(
    (c) =>
      (!needle || c.case_id.toLowerCase().includes(needle) || c.question.toLowerCase().includes(needle)) &&
      (!modality || c.modality === modality) &&
      (!difficulty || c.difficulty === difficulty) &&
      (answerable === "all" || c.answerable === (answerable === "yes")),
  );
  // A narrower filter can leave the offset past the end.
  const start = offset >= shown.length ? 0 : offset;
  const page = shown.slice(start, start + PAGE_SIZE);
  const filter = <T,>(set: (value: T) => void) => (value: T) => {
    set(value);
    setOffset(0);
  };

  return (
    <section aria-label="Cases" className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Search">
          <Input className="max-md:h-10 md:w-44" value={text} onChange={(event) => filter(setText)(event.target.value)} placeholder="Case id or question" />
        </Field>
        <Field label="Modality">
          <select className={SELECT} value={modality} onChange={(event) => filter(setModality)(event.target.value)}>
            <option value="">All</option>
            {MODALITIES.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </Field>
        <Field label="Difficulty">
          <select className={SELECT} value={difficulty} onChange={(event) => filter(setDifficulty)(event.target.value)}>
            <option value="">All</option>
            {DIFFICULTIES.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </Field>
        <div role="group" aria-label="Answerable" className="flex gap-1">
          {ANSWERABLE.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={answerable === value}
              onClick={() => filter(setAnswerable)(value)}
              className={cn(
                "h-10 rounded-md border px-2.5 text-meta md:h-8",
                answerable === value ? "border-brand bg-running-bg text-fg" : "border-line bg-card text-fg-2",
              )}
            >
              {label}
            </button>
          ))}
        </div>
        {onAdd && (
          <Button
            variant="outline"
            size="sm"
            className="max-md:h-10 md:ml-auto"
            onClick={() => {
              onAdd();
              setOffset(Math.floor(cases.length / PAGE_SIZE) * PAGE_SIZE);
            }}
          >
            <Plus aria-hidden="true" />
            Add case
          </Button>
        )}
      </div>

      {shown.length === 0 ? (
        <p className="text-meta text-fg-muted">No cases match the filters.</p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-lg border-separate border-spacing-y-1 text-left text-meta">
              <caption className="sr-only">Cases</caption>
              <thead className="text-fg-muted">
                <tr>
                  <th className="px-2 font-medium">Case</th>
                  <th className="px-2 font-medium">Question</th>
                  <th className="px-2 font-medium">Modality</th>
                  <th className="px-2 font-medium">Difficulty</th>
                  <th className="px-2 font-medium">Answerable</th>
                </tr>
              </thead>
              <tbody>
                {page.map((c) => {
                  const selected = c.case_id === selectedId;
                  return (
                    <tr
                      key={c.case_id}
                      aria-current={selected ? "true" : undefined}
                      onClick={() => onSelect(c.case_id)}
                      className={cn("cursor-pointer", selected ? "bg-nav-active text-on-nav-active" : "bg-raised text-fg-2 hover:bg-card")}
                    >
                      <td className="rounded-l-sm px-2 py-1.5 whitespace-nowrap">
                        <button type="button" className={cn("font-semibold max-md:min-h-10", !selected && "text-code-key")}>
                          <span aria-hidden="true">{selected ? "> " : ""}</span>
                          {c.case_id}
                        </button>
                        {invalid.has(c.case_id) && (
                          <span aria-label="This case has errors" className="ml-1 font-bold text-error">
                            !
                          </span>
                        )}
                      </td>
                      <td className="max-w-72 truncate px-2" title={c.question}>
                        {c.question}
                      </td>
                      <td className="px-2">{c.modality}</td>
                      <td className="px-2">{c.difficulty}</td>
                      <td className="rounded-r-sm px-2">{c.answerable ? "yes" : "no"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pager offset={start} shown={page.length} total={shown.length} pageSize={PAGE_SIZE} onChange={setOffset} />
        </>
      )}
    </section>
  );
}
