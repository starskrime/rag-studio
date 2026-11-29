"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import type { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  ACCEPT,
  MAX_UPLOAD_BYTES,
  checkFile,
  createVersion,
  formatBytes, invalidateDocuments, uploadDocument, type DocCreated, type DocVersion } from "@/lib/documents";

/** Pick a file and upload it with a determinate bar driven by real bytes sent. */
export function UploadDialog({
  kb,
  trigger,
  onUploaded,
  onVersioned,
}: {
  kb: string;
  trigger: ReactNode;
  onUploaded: (created: DocCreated) => void;
  onVersioned: (documentId: string, version: DocVersion) => void;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState({ loaded: 0, total: 0 });
  const [sent, setSent] = useState(false);
  const [pickError, setPickError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const abort = useRef<() => void>(() => undefined);

  /** Validate a chosen or dropped file in the browser; `null` clears the choice. */
  function pick(chosen: File | null) {
    const checked = chosen && checkFile(chosen);
    upload.reset();
    version.reset();
    setFile(chosen && checked && "format" in checked ? chosen : null);
    setPickError(checked && "error" in checked ? checked.error : null);
  }

  const upload = useMutation<DocCreated, ApiError, File>({
    mutationFn: (chosen) => {
      setProgress({ loaded: 0, total: chosen.size });
      setSent(false);
      const running = uploadDocument(kb, chosen, {
        progress: (loaded, total) => setProgress({ loaded, total }),
        sent: () => setSent(true),
      });
      abort.current = running.abort;
      return running.promise;
    },
    onSuccess: (created) => {
      void invalidateDocuments(queryClient, kb);
      setOpen(false);
      onUploaded(created);
    },
  });

  const duplicateOf = upload.error?.code === "duplicate_document" ? (upload.error.details as { existing_document_id: string }).existing_document_id : null;
  const version = useMutation<DocVersion, ApiError, string>({
    mutationFn: createVersion,
    onSuccess: (created, documentId) => {
      void invalidateDocuments(queryClient, kb);
      void queryClient.invalidateQueries({ queryKey: ["document", documentId] });
      setOpen(false);
      onVersioned(documentId, created);
    },
  });

  const failure = upload.error ?? version.error;
  const checked = file && checkFile(file);
  const format = checked && "format" in checked ? checked.format : "";
  const percent = progress.total ? Math.round((progress.loaded / progress.total) * 100) : 0;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) abort.current();
        if (next) {
          pick(null);
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (file) upload.mutate(file);
          }}
        >
          <DialogHeader>
            <DialogTitle>Upload document</DialogTitle>
            <DialogDescription>PDF, DOCX, HTML or TXT. Duplicates are detected by checksum.</DialogDescription>
          </DialogHeader>
          <input
            ref={picker}
            id="upload-file"
            type="file"
            aria-label="Choose file"
            accept={ACCEPT}
            className="peer sr-only"
            tabIndex={file ? -1 : 0}
            onChange={(event) => {
              const chosen = event.target.files?.[0];
              event.target.value = "";
              if (chosen) pick(chosen);
            }}
          />
          {file === null ? (
            <label
              htmlFor="upload-file"
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                const dropped = event.dataTransfer.files[0];
                if (dropped) pick(dropped);
              }}
              className={cn(
                "flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed border-line px-6 py-8 text-center text-fg-2 peer-focus-visible:ring-2 peer-focus-visible:ring-ring",
                dragging && "border-brand bg-running-bg",
              )}
            >
              <FileUp aria-hidden="true" className="size-6 text-fg-muted" />
              <span>Drag a file here, or</span>
              <span className={cn(buttonVariants({ variant: "outline" }), "max-md:h-10")}>Choose file</span>
              <span className="text-meta text-fg-muted">PDF, DOCX, HTML or TXT, up to {formatBytes(MAX_UPLOAD_BYTES)}</span>
            </label>
          ) : (
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2">
                <div className="min-w-0">
                  <p className="truncate font-semibold" title={file.name}>
                    {file.name}
                  </p>
                  <p className="text-meta text-fg-muted">{formatBytes(file.size)}</p>
                </div>
                <Badge variant="outline">{format}</Badge>
              </div>
              {!upload.isPending && (
                <div className="flex gap-2">
                  <Button type="button" variant="outline" size="sm" className="max-md:h-10" onClick={() => picker.current?.click()}>
                    Change
                  </Button>
                  <Button type="button" variant="outline" size="sm" className="max-md:h-10" onClick={() => pick(null)}>
                    Remove
                  </Button>
                </div>
              )}
              {upload.isPending && (
                <div className="flex flex-col gap-1">
                  <div
                    role="progressbar"
                    aria-label="Upload progress"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={sent ? 100 : percent}
                    className="h-2 overflow-hidden rounded-full bg-raised"
                  >
                    <div className="h-full bg-brand transition-[width]" style={{ width: `${sent ? 100 : percent}%` }} />
                  </div>
                  <p className="text-meta text-fg-muted">
                    {sent ? "Validating" : `${formatBytes(progress.loaded)} of ${formatBytes(progress.total)}`}
                  </p>
                </div>
              )}
            </div>
          )}
          {(pickError ?? failure) && (
            <p role="alert" className="text-meta text-error">
              {pickError ?? `${failure?.message} (correlation ID ${failure?.correlationId})`}
            </p>
          )}
          <DialogFooter>
            {upload.isPending ? (
              <Button type="button" variant="outline" className="max-md:h-10" onClick={() => {
                  abort.current();
                  upload.reset();
                }}
              >
                Cancel
              </Button>
            ) : (
              <>
                {duplicateOf ? (
                  <Button type="button" className="max-md:h-10" disabled={version.isPending} onClick={() => version.mutate(duplicateOf)}>
                    Create new version
                  </Button>
                ) : (
                  <Button type="submit" className="max-md:h-10" disabled={!file}>
                    {upload.isError ? "Retry" : "Upload"}
                  </Button>
                )}
              </>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
