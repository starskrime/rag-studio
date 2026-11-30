"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { diffRows, toUnifiedText, type DiffRow, type PromptVersion } from "@/lib/prompts";
import { cn } from "@/lib/utils";

const FIELDS = [
  { field: "system", label: "System prompt" },
  { field: "user", label: "User prompt" },
] as const;

const LABELS = { added: "added", removed: "removed" } as const;

/** Lines the two sides share sit in both columns; a removed run and the added run that replaced it share rows. */
function sideBySide(rows: DiffRow[]): [DiffRow | undefined, DiffRow | undefined][] {
  const pairs: [DiffRow | undefined, DiffRow | undefined][] = [];
  for (let i = 0; i < rows.length; ) {
    if (rows[i].kind === "same") {
      pairs.push([rows[i], rows[i]]);
      i++;
      continue;
    }
    const removed: DiffRow[] = [];
    const added: DiffRow[] = [];
    for (; i < rows.length && rows[i].kind !== "same"; i++) (rows[i].kind === "removed" ? removed : added).push(rows[i]);
    for (let line = 0; line < Math.max(removed.length, added.length); line++) pairs.push([removed[line], added[line]]);
  }
  return pairs;
}

function Cell({ row }: { row?: DiffRow }) {
  const changed = row && row.kind !== "same";
  return (
    <td className={cn("min-w-0 border-t border-line px-2 py-0.5 align-top", changed && "bg-raised")}>
      {row && (
        <div className="flex gap-2">
          <span aria-hidden="true" className="w-3 shrink-0 text-fg-muted">
            {row.kind === "added" ? "+" : row.kind === "removed" ? "-" : ""}
          </span>
          {changed && <span className="sr-only">{LABELS[row.kind as keyof typeof LABELS]}</span>}
          <span className="min-w-0 whitespace-pre-wrap break-words">
            {row.parts
              ? row.parts.map((part, index) =>
                  part.changed ? (
                    <mark key={index} className="bg-transparent font-bold text-fg underline decoration-2">
                      {part.text}
                    </mark>
                  ) : (
                    part.text
                  ),
                )
              : row.text}
          </span>
        </div>
      )}
    </td>
  );
}

/** Two revisions side by side, per field, with a toggle to the same diff as plain unified text. */
export function VersionDiff({ left, right }: { left: PromptVersion; right: PromptVersion }) {
  const [plain, setPlain] = useState(false);
  return (
    <section aria-label="Version comparison" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">
          Revision {left.revision} vs revision {right.revision}
        </h3>
        <Button type="button" variant="outline" size="sm" className="max-md:h-10" aria-pressed={plain} onClick={() => setPlain(!plain)}>
          {plain ? "Show side by side" : "Show as plain text"}
        </Button>
      </div>
      <p className="text-meta text-fg-muted">+ added lines, - removed lines; changed words are bold and underlined.</p>
      {FIELDS.map(({ field, label }) => {
        const rows = diffRows(left.template[field], right.template[field]);
        return (
          <div key={field} className="flex flex-col gap-1">
            <p className="text-meta text-fg-muted">{label}</p>
            {plain ? (
              <pre className="overflow-x-auto rounded-lg border border-line bg-card p-3 font-mono text-meta whitespace-pre-wrap break-words">
                {toUnifiedText(rows)}
              </pre>
            ) : (
              <table className="w-full table-fixed rounded-lg border border-line font-mono text-meta">
                <thead>
                  <tr className="text-left text-fg-muted">
                    <th scope="col" className="px-2 py-1 font-normal">
                      Revision {left.revision}
                    </th>
                    <th scope="col" className="px-2 py-1 font-normal">
                      Revision {right.revision}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sideBySide(rows).map(([a, b], index) => (
                    <tr key={index}>
                      <Cell row={a} />
                      <Cell row={b} />
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
    </section>
  );
}
