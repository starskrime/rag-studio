"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { FileDropZone } from "@/components/file-drop-zone";
import { StatusBadge, type Status } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, listKbs, type KbPage } from "@/lib/api";
import { checkFile, formatBytes, getDocument, invalidateDocuments, uploadDocument } from "@/lib/documents";

export type Uploaded = { documentId: string; versionId: string; filename: string; size: number; reused?: boolean };
type Row = { file: File; state: "ready" | "uploading" | "uploaded" | "failed"; loaded: number; invalid?: string; error?: ApiError; result?: Uploaded };

const SELECT = "h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50 md:h-8";
const MARKS: Record<Row["state"], { status: Status; label: string }> = {
  ready: { status: "pending", label: "Ready" },
  uploading: { status: "running", label: "Uploading" },
  uploaded: { status: "completed", label: "Uploaded" },
  failed: { status: "failed", label: "Failed" },
};

/** Without a start run: the wizard's own run is the only one. A duplicate (409) reuses the document already in the knowledge base, at its latest version. */
async function send(kb: string, file: File, progress: (loaded: number) => void): Promise<Uploaded> {
  try {
    const created = await uploadDocument(kb, file, { progress, sent: () => progress(file.size) }, false).promise;
    return { documentId: created.document.id, versionId: created.version.id, filename: created.document.filename, size: created.document.size_bytes };
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== "duplicate_document") throw error;
    const existing = await getDocument((error.details as { existing_document_id: string }).existing_document_id);
    return { documentId: existing.id, versionId: existing.latest_version.id, filename: existing.filename, size: existing.size_bytes, reused: true };
  }
}

function FileRow({ name, size, state, reused, detail, children }: { name: string; size: number; state: Row["state"]; reused?: boolean; detail?: ReactNode; children?: ReactNode }) {
  const mark = MARKS[state];
  return (
    <li className="flex flex-col gap-1 rounded-sm bg-raised px-3 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 truncate text-[#cbd5e1]" title={name}>
          {name}
        </span>
        <span className="text-meta text-[#9aaec2]">{formatBytes(size)}</span>
        <StatusBadge status={mark.status} label={reused ? "Already in this knowledge base" : mark.label} />
        {children}
      </div>
      {detail}
    </li>
  );
}

/** Phase 1: pick or drop files and the target knowledge base; "Upload and continue" sends them one by one. After that the list is read-only until Start over. */
export function FilesPhase({ kbId, onSelectKb, uploaded, onUploaded, onReset }: { kbId: string | null; onSelectKb: (id: string) => void; uploaded: Uploaded[]; onUploaded: (files: Uploaded[]) => void; onReset: () => void }) {
  const id = useId();
  const queryClient = useQueryClient();
  const [rows, setRows] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const kbs = useQuery<KbPage, ApiError>({ queryKey: ["kbs", "selector"], queryFn: () => listKbs({ limit: 200 }) });

  if (uploaded.length) {
    return (
      <div className="flex flex-col gap-3">
        <ul className="flex flex-col gap-1.5">
          {uploaded.map((file) => (
            <FileRow key={file.documentId} name={file.filename} size={file.size} state="uploaded" reused={file.reused} />
          ))}
        </ul>
        <Button type="button" variant="outline" className="self-start max-md:h-10" onClick={onReset}>
          Start over
        </Button>
      </div>
    );
  }
  if (kbs.error) return <ErrorState error={kbs.error} onRetry={() => void kbs.refetch()} />;
  if (kbs.isPending) return <Skeleton aria-busy="true" className="h-40" />;
  if (!kbs.data.items.length) {
    return (
      <EmptyState
        title="Create a knowledge base"
        description="Uploaded files go into a knowledge base. Create one first."
        action={
          <Button asChild size="sm" className="max-md:h-10">
            <Link href="/knowledge-bases">Open Knowledge Bases</Link>
          </Button>
        }
      />
    );
  }

  const add = (files: File[]) =>
    setRows((current) => [
      ...current,
      ...files.map<Row>((file) => {
        const checked = checkFile(file);
        return { file, state: "ready", loaded: 0, invalid: "error" in checked ? checked.error : undefined };
      }),
    ]);

  /** Uploads every row not yet uploaded, or only row `only` (Retry), and moves on once all of them are in. */
  async function upload(kb: string, only?: number) {
    setBusy(true);
    const next = [...rows];
    const update = (index: number, change: Partial<Row>) => {
      next[index] = { ...next[index], ...change };
      setRows([...next]);
    };
    for (const [index, row] of next.entries()) {
      if (row.state === "uploaded" || (only !== undefined && only !== index)) continue;
      update(index, { state: "uploading", loaded: 0, error: undefined });
      try {
        update(index, { state: "uploaded", result: await send(kb, row.file, (loaded) => update(index, { loaded })) });
      } catch (error) {
        update(index, { state: "failed", error: error as ApiError });
      }
    }
    setBusy(false);
    await invalidateDocuments(queryClient, kb);
    if (next.every((row) => row.state === "uploaded")) {
      const results = next.map((row) => row.result as Uploaded);
      onUploaded(results.filter((file, index) => results.findIndex((other) => other.documentId === file.documentId) === index));
    }
  }

  const canUpload = !!kbId && rows.length > 0 && !rows.some((row) => row.invalid) && !busy;
  return (
    <div className="flex flex-col gap-4">
      <FileDropZone onFiles={add} disabled={busy} />
      {rows.length > 0 && (
        <ul aria-label="Selected files" className="flex flex-col gap-1.5">
          {rows.map((row, index) => (
            <FileRow
              key={`${row.file.name}-${index}`}
              name={row.file.name}
              size={row.file.size}
              state={row.state}
              reused={row.result?.reused}
              detail={
                <>
                  {row.state === "uploading" && <div role="progressbar" aria-label={`Uploading ${row.file.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((row.loaded / (row.file.size || 1)) * 100)} className="h-1.5 overflow-hidden rounded-full bg-panel"><div className="h-full bg-brand transition-[width] motion-reduce:transition-none" style={{ width: `${(row.loaded / (row.file.size || 1)) * 100}%` }} /></div>}
                  {(row.invalid ?? row.error) && (
                    <p role="alert" className="text-meta text-error">
                      {row.invalid ?? `${row.error?.message} (correlation ID ${row.error?.correlationId})`}
                    </p>
                  )}
                </>
              }
            >
              {row.state === "failed" && (
                <Button type="button" variant="outline" size="sm" className="max-md:h-10" disabled={busy || !kbId} onClick={() => void upload(kbId as string, index)}>
                  Retry
                </Button>
              )}
              {row.state !== "uploading" && row.state !== "uploaded" && (
                <Button type="button" variant="outline" size="sm" className="max-md:h-10" aria-label={`Remove ${row.file.name}`} disabled={busy} onClick={() => setRows(rows.filter((_, i) => i !== index))}>
                  Remove
                </Button>
              )}
            </FileRow>
          ))}
        </ul>
      )}
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-kb`} className="font-medium">
          Target knowledge base
        </label>
        <select id={`${id}-kb`} className={SELECT} value={kbId ?? ""} disabled={busy || rows.some((row) => row.state === "uploaded")} onChange={(event) => onSelectKb(event.target.value)}>
          {!kbId && <option value="">Choose a knowledge base</option>}
          {kbs.data.items.map((kb) => (
            <option key={kb.id} value={kb.id}>
              {kb.name}
            </option>
          ))}
        </select>
      </div>
      <Button type="button" className="self-start max-md:h-10" disabled={!canUpload} onClick={() => void upload(kbId as string)}>
        {busy ? "Uploading" : "Upload and continue"}
      </Button>
    </div>
  );
}
