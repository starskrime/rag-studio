"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { FileDropZone } from "@/components/file-drop-zone";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { evalKeys, importFile, type Created, type DryRun } from "@/lib/evaluation-datasets";

const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";
const NOTE_MAX = 500;

/** Pick a CSV or JSON file, see a dry-run result (valid tile and preview, or the error table), then import it. */
export function ImportForm({ datasetId, onImported }: { datasetId?: string; onImported: (created: Created) => void }) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState<"json" | "csv">("json");
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [announcement, setAnnouncement] = useState("");

  const dry = useMutation<DryRun, ApiError, { file: File; format: "json" | "csv" }>({
    mutationFn: (args) => importFile<DryRun>({ ...args, dryRun: true, datasetId, name }),
  });
  const save = useMutation<Created, ApiError>({
    mutationFn: () => importFile<Created>({ file: file!, format, dryRun: false, datasetId, name, note }),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: evalKeys.all });
      setAnnouncement(
        created.created ? `Imported ${created.version.case_count} cases` : `Already imported: revision ${created.version.revision}`,
      );
      onImported(created);
    },
  });

  function choose(next: File, nextFormat: "json" | "csv") {
    setFile(next);
    setFormat(nextFormat);
    save.reset();
    dry.mutate({ file: next, format: nextFormat });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  const result = dry.data;
  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <StatusAnnouncer message={announcement} />
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="import-format">Format</Label>
        <select
          id="import-format"
          className={SELECT}
          value={format}
          onChange={(event) => file && choose(file, event.target.value as "json" | "csv")}
          disabled={!file}
        >
          <option value="json">JSON</option>
          <option value="csv">CSV</option>
        </select>
      </div>
      <FileDropZone
        multiple={false}
        accept=".csv,.json"
        hint="CSV or JSON"
        disabled={save.isPending}
        onFiles={([picked]) => picked && choose(picked, picked.name.toLowerCase().endsWith(".csv") ? "csv" : "json")}
      />
      {file && <p className="truncate text-meta text-fg-2" title={file.name}>{file.name}</p>}
      {!datasetId && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="import-name">Name (new dataset)</Label>
          <Input id="import-name" className="max-md:h-10" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} />
        </div>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="import-note">Note</Label>
        <Textarea id="import-note" value={note} maxLength={NOTE_MAX} onChange={(event) => setNote(event.target.value)} />
      </div>

      <div aria-busy={dry.isPending}>
        {dry.isPending && <p className="text-meta text-fg-muted">Checking the file</p>}
        {dry.error && (
          <p role="alert" className="text-meta text-error">
            {dry.error.message} (correlation ID {dry.error.correlationId})
          </p>
        )}
        {result?.valid && (
          <div className="flex flex-col gap-2">
            <div className="w-fit rounded-md border border-success-line bg-success-bg px-3 py-2 text-success">
              <p className="font-semibold">Valid: {result.case_count} cases</p>
              {result.identical_to_revision !== null && (
                <p className="text-meta">Identical to revision {result.identical_to_revision}; nothing new will be saved.</p>
              )}
            </div>
            <div className="overflow-x-auto rounded-md border border-line">
              <table className="w-full min-w-md text-left text-meta">
                <caption className="sr-only">Preview of the first cases</caption>
                <thead className="border-b border-line text-fg-muted">
                  <tr>
                    <th className="px-2 py-1.5 font-medium">Case</th>
                    <th className="px-2 py-1.5 font-medium">Question</th>
                    <th className="px-2 py-1.5 font-medium">Modality</th>
                  </tr>
                </thead>
                <tbody>
                  {result.preview.map((c) => (
                    <tr key={c.case_id} className="border-b border-line last:border-b-0">
                      <td className="px-2 py-1.5 text-code-key">{c.case_id}</td>
                      <td className="max-w-64 truncate px-2 py-1.5" title={c.question}>{c.question}</td>
                      <td className="px-2 py-1.5 text-fg-2">{c.modality}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        {result && !result.valid && (
          <div
            tabIndex={0}
            aria-label="Import errors"
            className="max-h-56 overflow-auto rounded-md border border-line bg-panel p-2 focus-visible:ring-2 focus-visible:ring-ring"
          >
            <table className="w-full min-w-md border-separate border-spacing-y-1 text-left text-meta">
              <thead className="text-fg-muted">
                <tr>
                  <th className="px-2 font-medium">Row</th>
                  <th className="px-2 font-medium">Field</th>
                  <th className="px-2 font-medium">Message</th>
                </tr>
              </thead>
              <tbody>
                {result.errors.map((e, index) => (
                  <tr key={index} className="bg-raised">
                    <td className="rounded-l-sm px-2 py-1.5 text-code-key">{e.row ?? "-"}</td>
                    <td className="px-2 py-1.5">{e.field ?? "-"}</td>
                    <td className="rounded-r-sm px-2 py-1.5 text-error">{e.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {save.error && (
        <p role="alert" className="text-meta text-error">
          {save.error.message} (correlation ID {save.error.correlationId})
        </p>
      )}
      <Button type="submit" className="max-md:h-10 md:self-end" disabled={!result?.valid || dry.isPending || save.isPending}>
        Import
      </Button>
    </form>
  );
}
