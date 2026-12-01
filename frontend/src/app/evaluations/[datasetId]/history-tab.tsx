"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { DiffView } from "@/components/diff-view";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { evalKeys, getDiff, type DatasetDiff, type DatasetVersion } from "@/lib/evaluation-datasets";
import { diffRows } from "@/lib/prompts";
import { Field, SELECT } from "../field";

const HASH_PREFIX = 12;

/** One diff value as text: a list is one item per line (objects as JSON), so line diffs show which item moved. */
const show = (value: unknown): string =>
  value === null || value === undefined
    ? ""
    : Array.isArray(value)
      ? value.map((item) => (typeof item === "string" ? item : JSON.stringify(item))).join("\n")
      : typeof value === "object"
        ? JSON.stringify(value)
        : String(value);

function DiffPanel({ datasetId, newer, older }: { datasetId: string; newer: DatasetVersion; older: DatasetVersion }) {
  const { data, error, isPending, refetch } = useQuery<DatasetDiff, ApiError>({
    queryKey: evalKeys.diff(datasetId, newer.id, older.id),
    queryFn: () => getDiff(datasetId, newer.id, older.id),
  });
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (isPending) return <Skeleton aria-busy="true" className="h-32" />;
  const labels: [string, string] = [`r${older.revision}`, `r${newer.revision}`];
  return (
    <section aria-label="Version comparison" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <h3 className="text-meta font-bold text-fg">
        r{older.revision} to r{newer.revision}
      </h3>
      <p className="text-meta text-fg-2">
        {data.added.length} added, {data.removed.length} removed, {data.changed.length} changed, {data.unchanged_count} unchanged
      </p>
      {data.manifest_changed && <p className="text-meta text-warning">Source manifest changed</p>}
      {data.rubric_changed && <p className="text-meta text-warning">Rubric changed</p>}
      <ul aria-label="Added and removed cases" className="flex flex-col gap-0.5 font-mono text-meta">
        {data.added.map((id) => (
          <li key={`+${id}`}>
            <span aria-hidden="true" className="inline-block w-3 text-fg-muted">+</span>
            <span className="sr-only">added</span> {id}
          </li>
        ))}
        {data.removed.map((id) => (
          <li key={`-${id}`}>
            <span aria-hidden="true" className="inline-block w-3 text-fg-muted">-</span>
            <span className="sr-only">removed</span> {id}
          </li>
        ))}
      </ul>
      {data.changed.map((change) => (
        <div key={change.case_id} className="flex flex-col gap-2">
          <p className="font-mono text-meta font-semibold text-code-key">
            <span aria-hidden="true">~ </span>
            <span className="sr-only">changed </span>
            {change.case_id}
          </p>
          {Object.entries(change.fields).map(([field, { before, after }]) => (
            <div key={field} className="flex flex-col gap-1">
              <p className="text-meta text-fg-muted">{field}</p>
              <DiffView rows={diffRows(show(before), show(after))} labels={labels} />
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}

/** Revision rows with Open and Compare-with-previous, two selects for any pair, and the diff of the chosen pair. */
export function HistoryTab({
  datasetId,
  versions,
  currentId,
  compare,
  onCompare,
  guard,
  onOpen,
}: {
  datasetId: string;
  /** Newest first. */
  versions: DatasetVersion[];
  currentId: string;
  /** Version ids of the compared pair, any order. */
  compare: [string, string] | null;
  onCompare: (pair: [string, string] | null) => void;
  guard: (render: (onClick?: () => void) => ReactElement, go: () => void) => ReactElement;
  onOpen: (versionId: string) => void;
}) {
  const pair = compare && compare.map((id) => versions.find((v) => v.id === id));
  const [newer, older] = pair?.every(Boolean) ? [...(pair as DatasetVersion[])].sort((a, b) => b.revision - a.revision) : [];
  return (
    <div className="flex flex-col gap-4">
      <section aria-label="Revisions" className="flex flex-col gap-2 rounded-md border border-line bg-panel p-3">
        <h2 className="text-meta font-bold text-fg">Revisions</h2>
        <div className="overflow-x-auto">
          <table className="w-full min-w-xl border-separate border-spacing-y-1 text-left text-meta">
            <thead className="text-fg-muted">
              <tr>
                <th className="px-2 font-medium">Revision</th>
                <th className="px-2 font-medium">Note</th>
                <th className="px-2 text-right font-medium">Cases</th>
                <th className="px-2 font-medium">Hash</th>
                <th className="px-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((version, index) => {
                const previous = versions[index + 1];
                return (
                  <tr key={version.id} aria-current={version.id === currentId ? "true" : undefined} className="bg-raised text-fg-2">
                    <td className="rounded-l-sm px-2 py-1.5 font-semibold whitespace-nowrap text-code-key">
                      r{version.revision}
                      {index === 0 && <span className="ml-2 rounded-full bg-success-bg px-2 font-normal text-success">● Latest</span>}
                    </td>
                    <td className="max-w-64 truncate px-2" title={version.note}>
                      {version.note || "-"}
                    </td>
                    <td className="px-2 text-right">{version.case_count}</td>
                    <td className="px-2 font-mono" title={version.content_hash}>
                      {version.content_hash.slice(0, HASH_PREFIX)}
                    </td>
                    <td className="rounded-r-sm px-2 whitespace-nowrap">
                      {guard(
                        (onClick) => (
                          <Button variant="ghost" size="sm" className="max-md:h-10" disabled={version.id === currentId} onClick={onClick} aria-label={`Open r${version.revision}`}>
                            Open
                          </Button>
                        ),
                        () => onOpen(version.id),
                      )}
                      {previous && (
                        <Button variant="ghost" size="sm" className="max-md:h-10" aria-label={`Compare r${version.revision} with previous`} onClick={() => onCompare([version.id, previous.id])}>
                          Compare with previous
                        </Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {versions.length > 1 && (
          <div className="flex flex-wrap items-end gap-2">
            {[0, 1].map((side) => (
              <Field key={side} label={side === 0 ? "Compare" : "With"}>
                <select
                  className={SELECT}
                  value={compare?.[side] ?? ""}
                  onChange={(event) => {
                    const next: [string, string] = [compare?.[0] ?? versions[0].id, compare?.[1] ?? versions[1].id];
                    next[side] = event.target.value;
                    onCompare(next[0] === next[1] ? null : next);
                  }}
                >
                  {!compare && <option value="">Choose</option>}
                  {versions.map((v) => (
                    <option key={v.id} value={v.id}>
                      r{v.revision}
                    </option>
                  ))}
                </select>
              </Field>
            ))}
            {compare && (
              <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => onCompare(null)}>
                Clear comparison
              </Button>
            )}
          </div>
        )}
      </section>
      {newer && older && <DiffPanel datasetId={datasetId} newer={newer} older={older} />}
    </div>
  );
}
