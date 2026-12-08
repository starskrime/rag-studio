"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { type Status, StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { formatBytes } from "@/lib/documents";
import { type LocalModel, type LocalModelStatus, deleteLocalModel, downloadLocalModel, listLocalModels, localModelsKey } from "@/lib/embeddings";
import { AddModelDialog } from "./add-model-dialog";
import { Connections } from "./connections";
import { RunModelDialog } from "./run-model-dialog";

const BADGE: Record<LocalModelStatus, Status> = { queued: "pending", downloading: "running", ready: "completed", failed: "failed", deleting: "running" };
const BUSY: LocalModelStatus[] = ["queued", "downloading", "deleting"];
const SUGGESTED = ["sentence-transformers/paraphrase-MiniLM-L3-v2", "sentence-transformers/all-mpnet-base-v2", "nomic-ai/nomic-embed-text-v1.5", "Qwen/Qwen3-Embedding-0.6B"];

function ModelRow({ model }: { model: LocalModel }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: localModelsKey });
  // The row exists only after a download with the license accepted, so a retry repeats that acceptance.
  const retry = useMutation<LocalModel, ApiError, void>({
    mutationFn: () => downloadLocalModel({ repo_id: model.repo_id, revision: model.revision, accept_license: true }),
    onSuccess: refresh,
  });
  const pct = model.size_bytes > 0 ? Math.min(100, Math.round((model.progress_bytes / model.size_bytes) * 100)) : 0;
  const downloading = model.status === "queued" || model.status === "downloading";
  const [running, setRunning] = useState(false);

  return (
    <li className="flex flex-col gap-2 rounded-lg border border-line bg-card px-3 py-2.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 truncate font-medium text-fg">{model.repo_id}</span>
        <StatusBadge status={BADGE[model.status]} label={model.status === "deleting" ? "Deleting" : undefined} />
        {model.status === "failed" && (
          <Button variant="outline" size="sm" className="max-md:h-10" disabled={retry.isPending} onClick={() => retry.mutate()}>
            <RotateCcw aria-hidden="true" />
            Retry
          </Button>
        )}
        {model.status === "ready" && (
          <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => setRunning(true)}>
            <Play aria-hidden="true" />
            Set as running model
          </Button>
        )}
        <ConfirmDialog
          title={`Delete ${model.repo_id}?`}
          description="Removes the downloaded files from the model volume."
          confirmLabel="Delete"
          trigger={
            <Button variant="ghost" size="icon-sm" aria-label={`Delete ${model.repo_id}`} disabled={downloading || model.status === "deleting"} title={downloading ? "Wait for the download to finish" : undefined}>
              <Trash2 aria-hidden="true" />
            </Button>
          }
          onConfirm={async () => {
            await deleteLocalModel(model.id);
            await refresh();
          }}
        />
      </div>
      <p className="text-meta text-fg-muted">
        {model.dimensions} dimensions · {model.max_input_tokens} max tokens · {formatBytes(model.size_bytes)} · {model.license ?? "license not stated"} · revision{" "}
        <span className="font-mono">{model.revision.slice(0, 12)}</span>
      </p>
      {model.status === "ready" && (
        <p className="text-meta text-fg-2">
          {model.variants.length === 0 ? "Not used by any index" : `Used by ${model.variants.map((v) => `${v.knowledge_base} r${v.revision}`).join(", ")}`}
        </p>
      )}
      {downloading && (
        <div role="progressbar" aria-label={`Download of ${model.repo_id}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} className="h-1.5 overflow-hidden rounded-full bg-panel">
          <div className="h-full bg-brand transition-[width] motion-reduce:transition-none" style={{ width: `${pct}%` }} />
        </div>
      )}
      {model.error && (
        <p role="alert" className="text-meta text-error">
          {model.error.message}
          {model.error.correlation_id && ` (correlation ID ${model.error.correlation_id})`}
        </p>
      )}
      {retry.error && (
        <p role="alert" className="text-meta text-error">
          {retry.error.message} (correlation ID {retry.error.correlationId})
        </p>
      )}
      {running && <RunModelDialog model={model} onClose={() => setRunning(false)} />}
    </li>
  );
}

export default function EmbeddingsPage() {
  const [addRepo, setAddRepo] = useState<string | null>(null);
  const models = useQuery<LocalModel[], ApiError>({
    queryKey: localModelsKey,
    queryFn: listLocalModels,
    refetchInterval: (query) => (query.state.data?.some((m) => BUSY.includes(m.status)) ? 2000 : false),
  });
  const data = models.data ?? [];
  const busy = data.filter((m) => BUSY.includes(m.status)).length;

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Embeddings"
        subtitle="Local embedding models downloaded from Hugging Face, served by the embeddings container."
        actions={
          <Button size="sm" className="max-md:h-10" onClick={() => setAddRepo("")}>
            <Plus aria-hidden="true" />
            Add model
          </Button>
        }
      />
      <StatusAnnouncer message={models.data ? `${data.length} models, ${busy} in progress` : ""} />
      {models.error ? (
        <ErrorState error={models.error} onRetry={() => void models.refetch()} />
      ) : !models.data ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-11" />
          ))}
        </div>
      ) : data.length === 0 ? (
        <EmptyState
          title="No local models yet"
          description="Download a sentence-transformers model to embed without an API key. Start with a small one:"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTED.map((repo) => (
                <Button key={repo} variant="outline" size="sm" className="max-md:h-10" onClick={() => setAddRepo(repo)}>
                  {repo}
                </Button>
              ))}
            </div>
          }
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {data.map((model) => (
            <ModelRow key={model.id} model={model} />
          ))}
        </ul>
      )}
      <AddModelDialog key={addRepo ?? "closed"} initialRepo={addRepo} onClose={() => setAddRepo(null)} />
      <Connections />
    </div>
  );
}
