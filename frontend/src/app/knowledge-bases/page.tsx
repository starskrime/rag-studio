"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import { deleteKb, listKbs, type ApiError, type KbPage } from "@/lib/api";
import { KbFormDialog } from "./kb-form-dialog";

const PAGE_SIZE = 20;
const SEARCH_DEBOUNCE_MS = 250;

function KnowledgeBases() {
  const queryClient = useQueryClient();
  const selected = useSelectedKb();
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [announcement, setAnnouncement] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search.trim());
      setOffset(0);
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [search]);

  const { data, error, isPending, refetch } = useQuery<KbPage, ApiError>({
    queryKey: ["kbs", { q, limit: PAGE_SIZE, offset }],
    queryFn: () => listKbs({ q, limit: PAGE_SIZE, offset }),
    placeholderData: keepPreviousData,
  });

  const remove = useMutation<void, ApiError, string>({
    mutationFn: deleteKb,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["kbs"] }),
  });

  const createButton = (
    <Button className="max-md:h-10">
      <Plus aria-hidden="true" />
      Create
    </Button>
  );

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Knowledge Bases" }]}
        title="Knowledge Bases"
        subtitle="Create, rename and delete knowledge bases"
        actions={<KbFormDialog trigger={createButton} onSaved={(saved) => setAnnouncement(`Knowledge base ${saved.name} created`)} />}
      />
      <StatusAnnouncer message={announcement} />
      <Input
        aria-label="Search knowledge bases"
        placeholder="Search by name"
        className="max-w-sm max-md:h-10"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />

      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          {[0, 1, 2, 3].map((row) => (
            <Skeleton key={row} className="h-11" />
          ))}
        </div>
      ) : data.total === 0 ? (
        q ? (
          <EmptyState
            title="No match"
            description={`No knowledge base matches "${q}".`}
            action={
              <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => setSearch("")}>
                Clear search
              </Button>
            }
          />
        ) : (
          <EmptyState
            title="No knowledge bases yet"
            description="Create a knowledge base to start organizing documents."
            action={<KbFormDialog trigger={createButton} onSaved={(saved) => setAnnouncement(`Knowledge base ${saved.name} created`)} />}
          />
        )
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full min-w-xl text-left">
              <thead className="border-b border-line text-meta text-fg-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Description</th>
                  <th className="px-3 py-2 font-medium">Created</th>
                  <th className="px-3 py-2 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((kb) => (
                  <tr key={kb.id} className="border-b border-line last:border-b-0">
                    <td className="max-w-56 truncate px-3 py-2.5 font-semibold" title={kb.name}>
                      {kb.name}
                    </td>
                    <td className="max-w-80 truncate px-3 py-2.5 text-fg-2" title={kb.description ?? undefined}>
                      {kb.description}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-fg-2">
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <time dateTime={kb.created_at} tabIndex={0}>
                            {new Date(kb.created_at).toLocaleString()}
                          </time>
                        </TooltipTrigger>
                        <TooltipContent>{kb.created_at}</TooltipContent>
                      </Tooltip>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex justify-end gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          className="max-md:h-10"
                          disabled={selected.kbId === kb.id}
                          onClick={() => selected.select(kb.id)}
                          aria-label={`Select ${kb.name}`}
                        >
                          {selected.kbId === kb.id ? "Selected" : "Select"}
                        </Button>
                        <KbFormDialog
                          kb={kb}
                          onSaved={(saved) => setAnnouncement(`Knowledge base ${saved.name} renamed`)}
                          trigger={
                            <Button variant="outline" size="sm" className="max-md:h-10" aria-label={`Rename ${kb.name}`}>
                              Rename
                            </Button>
                          }
                        />
                        <ConfirmDialog
                          title={`Delete ${kb.name}?`}
                          description={`This permanently deletes the knowledge base "${kb.name}".`}
                          confirmLabel="Delete"
                          trigger={
                            <Button variant="destructive" size="sm" className="max-md:h-10" aria-label={`Delete ${kb.name}`}>
                              Delete
                            </Button>
                          }
                          onConfirm={async () => {
                            await remove.mutateAsync(kb.id);
                            if (kb.id === selected.kbId) selected.clear();
                            if (data.items.length === 1 && offset > 0) setOffset(offset - PAGE_SIZE);
                            setAnnouncement(`Knowledge base ${kb.name} deleted`);
                          }}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between gap-3 text-meta text-fg-muted">
            <span>
              {offset + 1}-{offset + data.items.length} of {data.total}
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                className="max-md:h-10"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="max-md:h-10"
                disabled={offset + PAGE_SIZE >= data.total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// useSelectedKb reads the URL, which Next requires to sit under Suspense.
export default function KnowledgeBasesPage() {
  return (
    <Suspense>
      <KnowledgeBases />
    </Suspense>
  );
}
