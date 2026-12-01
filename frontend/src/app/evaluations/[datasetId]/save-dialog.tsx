"use client";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import type { summarizeDraft } from "@/lib/evaluation-datasets";
import { IssueTable } from "../issue-table";

export const NOTE_MAX = 500;

type InvalidDetail = { path: string; case_id: string | null; message: string };

/** The "Save as new version" dialog: a note, the local summary of the draft, and the server's refusal (invalid cases or a stale base) in place. */
export function SaveDialog({
  open,
  onOpenChange,
  summary,
  note,
  onNote,
  saving,
  error,
  identicalRevision,
  onSave,
  onReload,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  summary: ReturnType<typeof summarizeDraft>;
  note: string;
  onNote: (note: string) => void;
  saving: boolean;
  error: ApiError | null;
  /** Set when the server found the content already saved as this revision. */
  identicalRevision: number | null;
  onSave: () => void;
  onReload: () => Promise<void>;
}) {
  const stale = error?.code === "stale_parent";
  const invalid = error?.code === "invalid_cases" ? (error.details as InvalidDetail[]) : null;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Save as new version</DialogTitle>
          <DialogDescription>
            {summary.added} added, {summary.removed} removed, {summary.changed} changed. Earlier revisions stay as they are.
          </DialogDescription>
        </DialogHeader>
        <div className="-m-1 flex min-h-0 flex-col gap-3 overflow-y-auto p-1">
          <label className="flex flex-col gap-1.5 text-meta text-fg-2">
            Note ({note.length}/{NOTE_MAX})
            <Textarea value={note} maxLength={NOTE_MAX} onChange={(event) => onNote(event.target.value)} />
          </label>
          {identicalRevision !== null && (
            <p role="status" className="text-meta text-success">
              Identical to revision {identicalRevision}, nothing saved.
            </p>
          )}
          {stale && (
            <div role="alert" className="flex flex-col items-start gap-2 rounded-md border border-warning/40 bg-card p-3">
              <p className="font-semibold text-warning">Someone saved a newer revision.</p>
              <p className="text-meta text-fg-2">Your draft was started from an older revision, so it cannot be saved. Reload the latest to continue.</p>
              <ConfirmDialog
                title="Reload the latest revision?"
                description="Your unsaved edits are discarded and the latest revision opens."
                confirmLabel="Reload latest"
                trigger={
                  <Button type="button" variant="outline" size="sm" className="max-md:h-10">
                    Reload latest
                  </Button>
                }
                onConfirm={onReload}
              />
            </div>
          )}
          {invalid && (
            <div className="flex flex-col gap-2">
              <p role="alert" className="text-meta text-error">
                Some cases are invalid; they are marked with ! in the table.
              </p>
              <IssueTable label="Save errors" issues={invalid.map((d) => ({ row: d.case_id, field: d.path, message: d.message }))} />
            </div>
          )}
          {error && !stale && !invalid && (
            <p role="alert" className="text-meta text-error">
              {error.message} (correlation ID {error.correlationId})
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" className="max-md:h-10" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="button" className="max-md:h-10" disabled={saving || stale} onClick={onSave}>
            Save as new version
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
