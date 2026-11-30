"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, X } from "lucide-react";
import type { ReactNode } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import {
  SAMPLE_PAPER,
  createVersion,
  deleteDocument,
  documentFileUrl,
  formatBytes,
  getDocument,
  invalidateDocuments,
  type DocDetail,
  type DocVersion,
} from "@/lib/documents";
import { DocumentPreview } from "./document-preview";

const when = (iso: string) => new Date(iso).toLocaleString();

/** Metadata, versions and lifecycle actions for one document. */
export function DocumentDetail({
  kb,
  id,
  onClose,
  onAnnounce,
}: {
  kb: string;
  id: string;
  onClose: () => void;
  onAnnounce: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const { data: doc, error, refetch } = useQuery<DocDetail, ApiError>({
    queryKey: ["document", id],
    queryFn: () => getDocument(id),
  });

  const newVersion = useMutation<DocVersion, ApiError, void>({
    mutationFn: () => createVersion(id),
    onSuccess: (created) => {
      void invalidateDocuments(queryClient, kb);
      void queryClient.invalidateQueries({ queryKey: ["document", id] });
      onAnnounce(`Version ${created.version_number} created`);
    },
  });

  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!doc) return <Skeleton aria-busy="true" className="h-40" />;

  const isSample = doc.source_uri === SAMPLE_PAPER.source;
  const rows: [string, ReactNode][] = [
    ["Format", doc.format.toUpperCase()],
    ["Size", formatBytes(doc.size_bytes)],
    ["Pages", doc.page_count ?? "–"],
    ["SHA-256", <code key="sha" className="font-mono break-all">{doc.checksum}</code>],
    ["Created", when(doc.created_at)],
    ["Updated", when(doc.updated_at)],
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-2">
        <h2 className="min-w-0 text-body font-semibold break-words">{doc.filename}</h2>
        <Button variant="ghost" size="icon-sm" className="max-md:size-10" aria-label="Close details" onClick={onClose}>
          <X aria-hidden="true" />
        </Button>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-fg-2">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-fg-muted">{label}</dt>
            <dd className="min-w-0">{value}</dd>
          </div>
        ))}
      </dl>
      {doc.source_uri && (
        <p className="text-fg-2">
          Source:{" "}
          {isSample && `${SAMPLE_PAPER.title}, ${SAMPLE_PAPER.authors}. `}
          <a href={doc.source_uri} target="_blank" rel="noreferrer" className="text-brand underline">
            {doc.source_uri}
          </a>
        </p>
      )}
      <Button asChild variant="outline" size="sm" className="w-fit max-md:h-10">
        <a href={documentFileUrl(doc.id)} download={doc.filename}>
          <Download aria-hidden="true" />
          Download original
        </a>
      </Button>

      <DocumentPreview key={doc.id} doc={doc} />

      <section aria-labelledby="versions-heading" className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <h3 id="versions-heading" className="font-semibold">
            Versions
          </h3>
          <Button variant="outline" size="sm" className="max-md:h-10" disabled={newVersion.isPending} onClick={() => newVersion.mutate()}>
            New version
          </Button>
        </div>
        {newVersion.error && (
          <p role="alert" className="text-meta text-error">
            {newVersion.error.message} (correlation ID {newVersion.error.correlationId})
          </p>
        )}
        <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
          {[...doc.versions].reverse().map((version) => (
            <li key={version.id} className="flex justify-between gap-2 px-3 py-2">
              <span>Version {version.version_number}</span>
              <span className="text-fg-muted capitalize">{version.status}</span>
            </li>
          ))}
        </ul>
      </section>

      <ConfirmDialog
        title={`Delete ${doc.filename}?`}
        description={`This permanently deletes "${doc.filename}", its original file, all versions and anything built from them.`}
        confirmLabel="Delete"
        trigger={
          <Button variant="destructive" size="sm" className="w-fit max-md:h-10">
            Delete
          </Button>
        }
        onConfirm={async () => {
          await deleteDocument(doc.id);
          queryClient.removeQueries({ queryKey: ["document", id] });
          await invalidateDocuments(queryClient, kb);
          onAnnounce(`Document ${doc.filename} deleted`);
          onClose();
        }}
      />
    </div>
  );
}
