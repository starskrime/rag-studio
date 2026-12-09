"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ApiError } from "@/lib/api";
import { formatBytes } from "@/lib/documents";
import { type LocalModel, type ModelPreview, downloadBlocker, downloadLocalModel, localModelsKey, previewLocalModel } from "@/lib/embeddings";
import { getSettingsStatus } from "@/lib/settings";

export function ErrorLine({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-meta text-error">
      {error.message} (correlation ID {error.correlationId})
    </p>
  );
}

/** Preview a Hub repo (nothing is written), then start the background download. */
export function AddModelDialog({ initialRepo, onClose }: { initialRepo: string | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [repoId, setRepoId] = useState(initialRepo ?? "");
  const [accepted, setAccepted] = useState(false);
  const settings = useQuery({ queryKey: ["settings-status"], queryFn: getSettingsStatus });
  const preview = useMutation<ModelPreview, ApiError, string>({ mutationFn: previewLocalModel });
  const download = useMutation<LocalModel, ApiError, ModelPreview>({
    mutationFn: (p) => downloadLocalModel({ repo_id: p.repo_id, revision: p.revision, accept_license: accepted }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: localModelsKey });
      onClose();
    },
  });
  const shown = preview.data?.repo_id === repoId.trim() ? preview.data : undefined;
  const blocker = shown ? downloadBlocker(shown, accepted, settings.data?.credentials.hf_token.configured ?? false) : "Preview the model first.";

  return (
    <Dialog open={initialRepo !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            setAccepted(false);
            preview.mutate(repoId.trim());
          }}
        >
          <DialogHeader>
            <DialogTitle>Add an embedding model</DialogTitle>
            <DialogDescription>Any Hugging Face repository with a GGUF embedding model (one file is downloaded, Q8_0 preferred). The preview reads its card and config; nothing is downloaded until you confirm.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="repo-id">Repository</Label>
            <div className="flex gap-2">
              <Input id="repo-id" className="max-md:h-10" placeholder="owner/name" value={repoId} onChange={(event) => setRepoId(event.target.value)} autoComplete="off" />
              <Button type="submit" variant="outline" disabled={!repoId.trim() || preview.isPending}>
                {preview.isPending ? "Checking..." : "Preview"}
              </Button>
            </div>
          </div>
          <ErrorLine error={preview.error} />
          {shown && (
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 rounded-lg border border-line bg-card px-3 py-2.5 text-meta">
              <dt className="text-fg-muted">Revision</dt>
              <dd className="truncate font-mono text-fg-2">{shown.revision.slice(0, 12)}</dd>
              <dt className="text-fg-muted">Dimensions</dt>
              <dd className="text-fg-2">{shown.dimensions || "read at download"}</dd>
              <dt className="text-fg-muted">Max input tokens</dt>
              <dd className="text-fg-2">{shown.max_input_tokens}</dd>
              <dt className="text-fg-muted">Download size</dt>
              <dd className="text-fg-2">{formatBytes(shown.size_bytes)}</dd>
              <dt className="text-fg-muted">License</dt>
              <dd className="text-fg-2">{shown.license ?? "not stated"}</dd>
            </dl>
          )}
          {shown?.license_needs_accept && (
            <label className="flex items-center gap-2 text-meta text-fg-2">
              <input type="checkbox" checked={accepted} onChange={(event) => setAccepted(event.target.checked)} />I accept the {shown.license ?? "unstated"} license of {shown.repo_id}
            </label>
          )}
          {blocker && shown && <p className="text-meta text-fg-muted">{blocker}</p>}
          <ErrorLine error={download.error} />
          <DialogFooter>
            <Button type="button" disabled={!shown || blocker !== null || download.isPending} onClick={() => shown && download.mutate(shown)}>
              {download.isPending ? "Starting..." : "Download"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
