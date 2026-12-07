"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Pager } from "@/components/pager";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { evalKeys, importSeed, listDatasets, type Created, type DatasetListItem } from "@/lib/evaluation-datasets";
import type { Page } from "@/lib/prompts";
import { ImportForm } from "./import-form";
import { NewDatasetForm } from "./new-dataset-form";

const PAGE_SIZE = 25;
const HASH_PREFIX = 12;

export default function EvaluationsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [importing, setImporting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [announcement, setAnnouncement] = useState("");

  const { data, error, isPending, refetch } = useQuery<Page<DatasetListItem>, ApiError>({
    queryKey: evalKeys.list({ includeArchived, offset }),
    queryFn: () => listDatasets({ limit: PAGE_SIZE, offset, includeArchived }),
  });

  const open = (created: Created) => router.push(`/evaluations/${created.dataset.id}`);
  const seed = useMutation<Created, ApiError>({
    mutationFn: importSeed,
    // The seed name is taken by an archived dataset: show the archived list so the user finds it (archiving is one way, by design).
    onError: (error) => error.code === "dataset_archived" && setIncludeArchived(true),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: evalKeys.all });
      setAnnouncement(created.created ? "Imported the Transformer dataset" : `Already imported: revision ${created.version.revision}`);
      open(created);
    },
  });

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Evaluations"
        subtitle="Versioned question sets with evidence anchored to the source PDF"
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" className="max-md:h-10" onClick={() => setCreating(true)}>
              <Plus aria-hidden="true" />
              New dataset
            </Button>
            <Button className="max-md:h-10" onClick={() => setImporting(true)}>
              <Upload aria-hidden="true" />
              Import dataset
            </Button>
          </div>
        }
      />
      <StatusAnnouncer message={announcement} />
      <Dialog open={importing} onOpenChange={setImporting}>
        <DialogContent className="flex max-h-[90dvh] flex-col sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>Import dataset</DialogTitle>
            <DialogDescription>Upload a CSV or JSON file. It is checked first; nothing is saved until you import.</DialogDescription>
          </DialogHeader>
          <ImportForm onImported={open} />
        </DialogContent>
      </Dialog>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>New dataset</DialogTitle>
            <DialogDescription>Start empty and add cases one by one; each save is a new immutable revision.</DialogDescription>
          </DialogHeader>
          <NewDatasetForm onCreated={(dataset) => router.push(`/evaluations/${dataset.id}`)} />
        </DialogContent>
      </Dialog>

      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          {[0, 1, 2].map((row) => (
            <Skeleton key={row} className="h-11" />
          ))}
        </div>
      ) : data.total === 0 && !includeArchived ? (
        <EmptyState
          title="No evaluation datasets yet"
          description="Import the bundled Transformer dataset, import your own CSV or JSON, or create one and add cases by hand."
          action={
            <div className="flex flex-col items-center gap-2">
              <div className="flex flex-wrap justify-center gap-2">
                <Button className="max-md:h-10" disabled={seed.isPending} onClick={() => seed.mutate()}>
                  Import bundled Transformer dataset
                </Button>
                <Button variant="outline" className="max-md:h-10" onClick={() => setImporting(true)}>
                  Import file
                </Button>
                <Button variant="outline" className="max-md:h-10" onClick={() => setCreating(true)}>
                  Create dataset
                </Button>
              </div>
              {seed.error && (
                <p role="alert" className="text-meta text-error">
                  {seed.error.message} (correlation ID {seed.error.correlationId})
                </p>
              )}
            </div>
          }
        />
      ) : (
        <section aria-label="Datasets" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-meta font-bold text-fg">Datasets</h2>
            <label className="flex items-center gap-2 text-meta text-fg-2 max-md:min-h-10">
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={(event) => {
                  setIncludeArchived(event.target.checked);
                  setOffset(0);
                }}
              />
              Show archived
            </label>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-2xl border-separate border-spacing-y-1 text-left text-meta">
              <thead className="text-fg-muted">
                <tr>
                  <th className="px-3 font-medium">Name</th>
                  <th className="px-3 font-medium">Revision</th>
                  <th className="px-3 text-right font-medium">Cases</th>
                  <th className="px-3 text-right font-medium">Answerable</th>
                  <th className="px-3 text-right font-medium">Unanswerable</th>
                  <th className="px-3 font-medium">Hash</th>
                  <th className="px-3 font-medium">Created</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((dataset) => {
                  const latest = dataset.latest_version;
                  return (
                    <tr key={dataset.id} className="h-[25px] bg-raised text-fg-2">
                      <td className="max-w-64 rounded-l-sm px-3 py-1.5 font-semibold text-code-key">
                        <div className="flex items-center gap-2">
                          <Link href={`/evaluations/${dataset.id}`} title={dataset.name} className="truncate hover:underline max-md:inline-block max-md:min-h-10 max-md:leading-10">
                            {dataset.name}
                          </Link>
                          {dataset.archived_at && <StatusBadge status="pending" label="Archived" />}
                        </div>
                      </td>
                      <td className="px-3">{latest ? `r${latest.revision}` : "-"}</td>
                      <td className="px-3 text-right">{latest?.case_count ?? 0}</td>
                      <td className="px-3 text-right">{latest?.answerable_count ?? 0}</td>
                      <td className="px-3 text-right">{latest ? latest.case_count - latest.answerable_count : 0}</td>
                      <td className="px-3 font-mono" title={latest?.content_hash}>
                        {latest?.content_hash.slice(0, HASH_PREFIX) ?? "-"}
                      </td>
                      <td className="rounded-r-sm px-3 whitespace-nowrap">
                        <time dateTime={dataset.created_at}>{new Date(dataset.created_at).toLocaleString()}</time>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.total === 0 ? (
            <p className="text-meta text-fg-muted">No datasets, archived or not.</p>
          ) : (
            <Pager offset={offset} shown={data.items.length} total={data.total} pageSize={PAGE_SIZE} onChange={setOffset} />
          )}
        </section>
      )}
    </div>
  );
}
