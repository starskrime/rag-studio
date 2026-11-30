"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import type { PromptVersion } from "@/lib/prompts";

/** Revisions newest first; two checkboxes pick a pair to compare, Restore copies an older one forward. */
export function VersionHistory({
  versions,
  currentId,
  compare,
  onCompare,
  onRestore,
  onSetDefault,
  defaultVersionId,
}: {
  versions: PromptVersion[];
  currentId: string;
  compare: [string, string] | null;
  onCompare: (pair: [string, string] | null) => void;
  onRestore: (version: PromptVersion) => Promise<void>;
  onSetDefault: (version: PromptVersion) => Promise<void>;
  defaultVersionId: string | null;
}) {
  const [picked, setPicked] = useState<string[]>(compare ?? []);
  const [error, setError] = useState<string | null>(null);
  const current = versions.find((version) => version.id === currentId);
  const latestId = versions[0]?.id;

  function toggle(id: string) {
    const next = picked.includes(id) ? picked.filter((other) => other !== id) : [...picked.slice(-1), id];
    setPicked(next);
    onCompare(next.length === 2 ? [next[0], next[1]] : null);
  }

  return (
    <section aria-label="Version history" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">History</h3>
        {current && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="max-md:h-10"
            disabled={current.id === defaultVersionId}
            onClick={() => {
              setError(null);
              onSetDefault(current).catch((caught: Error) => setError(caught.message));
            }}
          >
            {current.id === defaultVersionId ? `Revision ${current.revision} is the default` : `Set revision ${current.revision} as default`}
          </Button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-meta text-error">
          {error}
        </p>
      )}
      <p className="text-meta text-fg-muted">Tick two revisions to compare them.</p>
      <ul className="flex flex-col gap-2">
        {versions.map((version) => (
          <li key={version.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line p-2">
            <label className="flex items-center gap-2 max-md:min-h-10">
              <input type="checkbox" checked={picked.includes(version.id)} onChange={() => toggle(version.id)} />
              <span className="font-semibold">Revision {version.revision}</span>
            </label>
            {version.id === defaultVersionId && <StatusBadge status="completed" label="Default" />}
            {version.id === currentId && <span className="text-meta text-fg-2">Selected</span>}
            <span className="min-w-0 flex-1 basis-32 truncate text-fg-2" title={version.note ?? undefined}>
              {version.note ?? "No note"}
            </span>
            <time dateTime={version.created_at} className="text-meta text-fg-muted">
              {new Date(version.created_at).toLocaleString()}
            </time>
            <code className="text-meta text-fg-muted" title={version.content_hash}>
              {version.content_hash.slice(0, 8)}
            </code>
            {version.id !== latestId && (
              <ConfirmDialog
                title={`Restore revision ${version.revision}?`}
                description={`Saves its content as a new revision on top of ${versions[0].revision}. Unsaved edits are discarded; nothing is overwritten.`}
                confirmLabel="Restore"
                trigger={
                  <Button variant="outline" size="sm" className="max-md:h-10">
                    Restore
                  </Button>
                }
                onConfirm={() => onRestore(version)}
              />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
