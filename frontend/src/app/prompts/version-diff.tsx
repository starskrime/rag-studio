"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DiffView } from "@/components/diff-view";
import { diffRows, TEMPLATE_FIELDS, toUnifiedText, type PromptVersion } from "@/lib/prompts";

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
      {TEMPLATE_FIELDS.map(({ field, label }) => {
        const rows = diffRows(left.template[field], right.template[field]);
        return (
          <div key={field} className="flex flex-col gap-1">
            <p className="text-meta text-fg-muted">{label}</p>
            {plain ? (
              <pre className="overflow-x-auto rounded-lg border border-line bg-card p-3 font-mono text-meta whitespace-pre-wrap break-words">
                {toUnifiedText(rows)}
              </pre>
            ) : (
              <DiffView rows={rows} labels={[`Revision ${left.revision}`, `Revision ${right.revision}`]} />
            )}
          </div>
        );
      })}
    </section>
  );
}
