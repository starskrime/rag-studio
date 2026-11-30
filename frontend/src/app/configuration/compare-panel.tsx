"use client";

import { useQuery } from "@tanstack/react-query";
import { ErrorState } from "@/components/error-state";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { compareVersions, configKeys, getPath, show, type Comparison, type ConfigSchema, type ConfigVersion } from "@/lib/config";

/** What changed between two revisions, grouped like the form; `a` is the older one. */
export function ComparePanel({ schema, a, b }: { schema: ConfigSchema; a: ConfigVersion; b: ConfigVersion }) {
  const result = useQuery<Comparison, ApiError>({ queryKey: configKeys.compare(a.id, b.id), queryFn: () => compareVersions(a.id, b.id) });
  if (result.error) return <ErrorState error={result.error} onRetry={() => result.refetch()} />;
  if (!result.data) return <Skeleton aria-busy="true" className="h-32" />;

  const modelPaths = new Set(schema.ui_fields.filter((field) => field.model_kind).map((field) => field.path));
  const prices = getPath(b.effective, "pricing.models") as Record<string, unknown>;
  const { changes, requires_new_index_variant } = result.data;

  return (
    <section aria-label="Comparison" className="flex flex-col gap-3">
      <h3 className="flex flex-wrap items-center gap-2 font-semibold">
        Revision {a.revision} to {b.revision}
        {requires_new_index_variant && <Badge variant="outline">Requires new index variant</Badge>}
      </h3>
      {changes.length === 0 && <p className="text-fg-muted">The two revisions are identical.</p>}
      {schema.groups.map((group) => {
        const inGroup = changes.filter((change) => change.group === group.key);
        if (inGroup.length === 0) return null;
        return (
          <div key={group.key} className="flex flex-col gap-1.5">
            <h4 className="text-meta font-semibold uppercase text-fg-muted">{group.title}</h4>
            <ul className="flex flex-col gap-1.5">
              {inGroup.map((change) => (
                <li key={change.path} className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-line p-2">
                  <code className="text-meta">{change.path}</code>
                  <span className="text-error line-through">{show(change.a)}</span>
                  <span aria-hidden="true">to</span>
                  <span className="sr-only">changed to</span>
                  <span className="font-semibold">{show(change.b)}</span>
                  {change.unit && <span className="text-meta text-fg-muted">{change.unit}</span>}
                  {change.requires_new_index_variant && <Badge variant="outline">New index variant</Badge>}
                  {modelPaths.has(change.path) && typeof change.b === "string" && !(change.b in prices) && <Badge variant="outline">Cost unavailable</Badge>}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </section>
  );
}
