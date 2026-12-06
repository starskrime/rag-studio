import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { ErrorState } from "@/components/error-state";
import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { evalKeys, listDatasets, listVersions, type DatasetListItem } from "@/lib/evaluation-datasets";
import type { Page } from "@/lib/prompts";

export const SELECT = "h-10 w-full rounded-lg border border-input bg-card px-2.5 md:h-8";

/** Phase 1: one dataset and one of its immutable versions; every variant is run over exactly these cases. */
export function DatasetStep({ datasetId, versionId, onChange }: { datasetId: string; versionId: string; onChange: (datasetId: string, versionId: string) => void }) {
  const datasets = useQuery<Page<DatasetListItem>, ApiError>({ queryKey: evalKeys.list({ includeArchived: false, offset: 0 }), queryFn: () => listDatasets({ limit: 200, offset: 0, includeArchived: false }) });
  const versions = useQuery({ queryKey: evalKeys.versions(datasetId), queryFn: () => listVersions(datasetId), enabled: !!datasetId });
  // The step opens on the first dataset and its latest version instead of an empty choice.
  const first = datasets.data?.items[0];
  useEffect(() => {
    if (!datasetId && first) onChange(first.id, first.latest_version?.id ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onChange is a new function each render
  }, [datasetId, first]);

  if (datasets.error) return <ErrorState error={datasets.error} onRetry={() => datasets.refetch()} />;
  if (!datasets.data) return <Skeleton aria-busy="true" className="h-24" />;
  if (datasets.data.items.length === 0) return <EmptyState title="No evaluation datasets" description="Import a dataset first; an experiment runs over one dataset version." />;
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <label className="flex flex-col gap-1 text-meta text-fg-2">
        Dataset
        <select className={SELECT} value={datasetId} onChange={(event) => onChange(event.target.value, datasets.data.items.find((dataset) => dataset.id === event.target.value)?.latest_version?.id ?? "")}>
          <option value="">Choose a dataset</option>
          {datasets.data.items.map((dataset) => (
            <option key={dataset.id} value={dataset.id}>{dataset.name}</option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-meta text-fg-2">
        Version
        <select className={SELECT} value={versionId} disabled={!datasetId} onChange={(event) => onChange(datasetId, event.target.value)}>
          <option value="">Choose a version</option>
          {versions.data?.items.map((version) => (
            <option key={version.id} value={version.id}>r{version.revision} - {version.case_count} cases</option>
          ))}
        </select>
      </label>
    </div>
  );
}
