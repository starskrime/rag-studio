"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ConfigVersion } from "@/lib/config";

/** Revisions newest first; two checkboxes pick a pair to compare, Open shows one in the editor. */
export function VersionHistory({
  versions,
  currentId,
  compare,
  onCompare,
  onOpen,
}: {
  versions: ConfigVersion[];
  currentId: string;
  compare: [string, string] | null;
  onCompare: (pair: [string, string] | null) => void;
  onOpen: (version: ConfigVersion) => void;
}) {
  const [picked, setPicked] = useState<string[]>(compare ?? []);

  function toggle(id: string) {
    const next = picked.includes(id) ? picked.filter((other) => other !== id) : [...picked.slice(-1), id];
    setPicked(next);
    onCompare(next.length === 2 ? [next[0], next[1]] : null);
  }

  return (
    <section aria-label="Version history" className="flex flex-col gap-3">
      <h3 className="font-semibold">History</h3>
      <p className="text-meta text-fg-muted">Tick two revisions to compare them. Saving from an older revision appends a new one.</p>
      <ul className="flex flex-col gap-2">
        {versions.map((version) => (
          <li key={version.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line p-2">
            <label className="flex items-center gap-2 max-md:min-h-10">
              <input type="checkbox" checked={picked.includes(version.id)} onChange={() => toggle(version.id)} />
              <span className="font-semibold">Revision {version.revision}</span>
            </label>
            {version.id === currentId && <span className="text-meta text-fg-2">Selected</span>}
            <span className="min-w-0 flex-1 basis-32 truncate text-fg-2" title={version.note ?? undefined}>
              {version.note ?? "No note"}
            </span>
            <time dateTime={version.created_at} className="text-meta text-fg-muted">
              {new Date(version.created_at).toLocaleString()}
            </time>
            <code className="text-meta text-fg-muted" title={version.hash}>
              {version.hash.slice(0, 8)}
            </code>
            {version.id !== currentId && (
              <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => onOpen(version)}>
                Open
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
