"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { useState } from "react";
import { ErrorState } from "@/components/error-state";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { ApiError } from "@/lib/api";
import {
  type LocalModel,
  type RuntimeStatus,
  getRuntime,
} from "@/lib/embeddings";

/** The app has no Docker socket: it shows the start command and polls TEI until it serves this model. */
export function RunModelDialog({
  model,
  onClose,
}: {
  model: LocalModel;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const command = `LOCAL_EMBEDDINGS_MODEL=${model.repo_id.replace("/", "--")}/${model.revision} docker compose --profile local-embeddings up -d embeddings`;
  const runtime = useQuery<RuntimeStatus, ApiError>({
    queryKey: ["embeddings-runtime"],
    queryFn: getRuntime,
    refetchInterval: (query) =>
      query.state.data?.catalog_id === model.catalog_id ? false : 2000,
  });
  const running = runtime.data?.catalog_id === model.catalog_id;
  const status = running
    ? "Running"
    : runtime.data?.reachable
      ? "The embeddings container runs another model"
      : "Waiting for the embeddings container…";

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Set {model.repo_id} as the running model</DialogTitle>
          <DialogDescription>
            The embeddings container serves one model at a time. Run this
            command in the project folder; this dialog follows its progress.
          </DialogDescription>
        </DialogHeader>
        <pre className="overflow-x-auto whitespace-pre-wrap break-all rounded-lg border border-line bg-panel px-3 py-2.5 font-mono text-meta text-fg">
          {command}
        </pre>
        <div className="flex flex-wrap items-center gap-3">
          {/* The clipboard API exists only in a secure context (https or localhost); the command stays selectable either way. */}
          {navigator.clipboard && (
            <Button
              variant="outline"
              size="sm"
              className="max-md:h-10"
              onClick={() =>
                void navigator.clipboard
                  .writeText(command)
                  .then(() => setCopied(true))
              }
            >
              <Copy aria-hidden="true" />
              {copied ? "Copied" : "Copy command"}
            </Button>
          )}
          {runtime.data && (
            <StatusBadge
              status={running ? "completed" : "running"}
              label={status}
            />
          )}
        </div>
        <StatusAnnouncer message={runtime.data ? status : ""} />
        {runtime.error && (
          <ErrorState
            error={runtime.error}
            onRetry={() => void runtime.refetch()}
          />
        )}
        <DialogFooter>
          <Button onClick={onClose}>{running ? "Done" : "Close"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
