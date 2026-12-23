"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactElement } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { DiscardGuard } from "@/components/discard-guard";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import { useUnsavedWarning } from "@/hooks/use-unsaved-warning";
import type { ApiError } from "@/lib/api";
import {
  archiveDataset,
  evalKeys,
  getDataset,
  getVersion,
  listVersions,
  NEW_CASE,
  saveVersion,
  summarizeDraft,
  type Dataset,
  type DatasetVersion,
  type EvalCase,
  type ManifestEntry,
  type VersionDetail,
} from "@/lib/evaluation-datasets";
import type { Page } from "@/lib/prompts";
import { ExperimentsTable } from "@/app/experiments/experiments-table";
import { ImportForm } from "../import-form";
import { CaseEditor } from "./case-editor";
import { CasesTable } from "./cases-table";
import { HistoryTab } from "./history-tab";
import { SaveDialog } from "./save-dialog";

type Draft = { base: string; cases: EvalCase[]; manifest: ManifestEntry[] };

export function DatasetView({ datasetId }: { datasetId: string }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { kbId } = useSelectedKb();
  const wide = useMediaQuery(WIDE_QUERY);
  const medium = useMediaQuery("(min-width: 768px)");
  // The draft is kept with the version it was started from, so it can never leak onto another version.
  const [edit, setEdit] = useState<Draft | null>(null);
  const [saveOpen, setSaveOpen] = useState(false);
  const [note, setNote] = useState("");
  const [identical, setIdentical] = useState<number | null>(null);
  const [announcement, setAnnouncement] = useState("");

  const tab = searchParams.get("tab") ?? "cases";
  const caseId = searchParams.get("case");
  const compareParam = searchParams.get("compare")?.split(",");
  const compare = compareParam?.length === 2 ? ([compareParam[0], compareParam[1]] as [string, string]) : null;

  /** Sets the given URL params (a missing value clears the key) and keeps the rest, including ?kb. */
  function setParams(patch: Record<string, string | undefined>) {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(patch)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    router.replace(`${pathname}?${next}`);
  }

  const versions = useQuery<Page<DatasetVersion>, ApiError>({ queryKey: evalKeys.versions(datasetId), queryFn: () => listVersions(datasetId) });
  const latest = versions.data?.items[0];
  // A draft pins its base: when the latest moves under it (a stale save), the draft stays visible instead of vanishing.
  const versionId = searchParams.get("version") ?? edit?.base ?? latest?.id;
  const detail = useQuery<VersionDetail, ApiError>({
    queryKey: evalKeys.version(datasetId, versionId as string),
    queryFn: () => getVersion(datasetId, versionId as string),
    enabled: !!versionId,
  });
  const empty = versions.data?.items.length === 0;
  const dataset = useQuery<Dataset, ApiError>({ queryKey: evalKeys.dataset(datasetId), queryFn: () => getDataset(datasetId), enabled: empty });
  // A dataset made in the UI has no revision yet: its draft starts from an unsaved r0 with no cases, and the first save makes r1.
  const version: VersionDetail | undefined =
    detail.data ??
    (empty && dataset.data
      ? {
          ...dataset.data,
          id: "",
          dataset_id: datasetId,
          revision: 0,
          parent_version_id: null,
          content_hash: "",
          note: "",
          source_manifest: [],
          rubric: { correctness: "", faithfulness: "", abstention: "" },
          cases: [],
        }
      : undefined);
  const readOnly = !!version && !!latest && version.id !== latest.id;
  const draft = version && (edit?.base === version.id ? edit : { base: version.id, cases: version.cases, manifest: version.source_manifest });
  const changes = version && draft ? summarizeDraft(version.cases, draft.cases) : { added: 0, removed: 0, changed: 0 };
  const dirty = !!version && !!draft && (changes.added + changes.removed + changes.changed > 0 || JSON.stringify(draft.manifest) !== JSON.stringify(version.source_manifest));
  const draftChanges = changes.added + changes.removed + changes.changed + (draft ? draft.manifest.length - (version?.source_manifest.length ?? 0) : 0);
  useUnsavedWarning(dirty);

  const save = useMutation<DatasetVersion, ApiError>({
    mutationFn: () =>
      saveVersion(datasetId, {
        parent_version_id: detail.data?.id ?? null,
        cases: draft!.cases,
        source_manifest: draft!.manifest,
        rubric: version!.rubric,
        note: note.trim(),
      }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: evalKeys.all });
      if (versions.data?.items.some((v) => v.id === saved.id)) {
        setIdentical(saved.revision);
        setAnnouncement(`Identical to revision ${saved.revision}, nothing saved`);
        return;
      }
      setEdit(null);
      setSaveOpen(false);
      setNote("");
      setParams({ version: saved.id });
      setAnnouncement(`Saved revision ${saved.revision}`);
    },
    // A stale parent means the latest moved: refresh the list so "Reload latest" lands on it.
    onError: (error) => error.code === "stale_parent" && void queryClient.invalidateQueries({ queryKey: evalKeys.versions(datasetId) }),
  });

  const archive = useMutation<unknown, ApiError>({
    mutationFn: () => archiveDataset(datasetId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: evalKeys.all });
      router.push("/evaluations");
    },
  });

  function commit(cases: EvalCase[], manifest = draft!.manifest) {
    setEdit({ base: version!.id, cases, manifest });
    setIdentical(null);
  }

  const guard = (render: (onClick?: () => void) => ReactElement, go: () => void) => (
    <DiscardGuard dirty={dirty} description="Opening another revision discards the edits to this one." onDiscard={() => setEdit(null)} render={render} go={go} />
  );
  const open = (id: string | undefined) => setParams({ version: id, case: undefined, compare: undefined });

  if (versions.error) return <ErrorState error={versions.error} onRetry={() => versions.refetch()} />;
  if (detail.error) return <ErrorState error={detail.error} onRetry={() => detail.refetch()} />;
  if (dataset.error) return <ErrorState error={dataset.error} onRetry={() => dataset.refetch()} />;
  if (!versions.data || !version || !draft) {
    return (
      <div aria-busy="true" className="flex flex-col gap-3">
        <Skeleton className="h-12" />
        <Skeleton className="h-16" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  const answerable = version.cases.filter((c) => c.answerable).length;
  const selected = draft.cases.find((c) => c.case_id === caseId);
  const invalid = new Set(
    save.error?.code === "invalid_cases" ? (save.error.details as { case_id: string | null }[]).flatMap((d) => (d.case_id ? [d.case_id] : [])) : [],
  );
  const closeEditor = () => setParams({ case: undefined });

  const editor = selected ? (
    <CaseEditor
      value={selected}
      otherIds={draft.cases.filter((c) => c !== selected).map((c) => c.case_id)}
      manifest={draft.manifest}
      kbId={kbId}
      readOnly={readOnly}
      idEditable={!version.cases.some((c) => c.case_id === selected.case_id)}
      onChange={(next) => {
        commit(draft.cases.map((c) => (c === selected ? next : c)));
        if (next.case_id !== selected.case_id) setParams({ case: next.case_id });
      }}
      onAddDocument={(entry) => commit(draft.cases, [...draft.manifest, entry])}
      onRemove={() => {
        commit(draft.cases.filter((c) => c !== selected));
        closeEditor();
      }}
    />
  ) : (
    <EmptyState title="Select a case" description="Pick a case in the table to see and edit all of its fields." />
  );

  const table = (
    <CasesTable
      cases={draft.cases}
      selectedId={caseId}
      invalid={invalid}
      onSelect={(id) => setParams({ case: id })}
      onAdd={
        readOnly
          ? undefined
          : () => {
              let n = draft.cases.length + 1;
              while (draft.cases.some((c) => c.case_id === `case-${n}`)) n++;
              commit([...draft.cases, { ...NEW_CASE, case_id: `case-${n}` }]);
              setParams({ case: `case-${n}` });
            }
      }
    />
  );

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Evaluations", href: "/evaluations" }, { label: version.name }]}
        title={version.name}
        subtitle={version.description || undefined}
        actions={
          <div className="flex flex-wrap gap-2">
            {/* Experiments run on a saved revision, so an unsaved r0 has nothing to run yet. */}
            {version.id && (
              <DiscardGuard
                dirty={dirty}
                description="The experiment runs on the saved revision; leaving discards the edits to this one."
                onDiscard={() => setEdit(null)}
                render={(onClick) => (
                  <Button size="sm" className="max-md:h-10" onClick={onClick}>
                    Run experiment
                  </Button>
                )}
                go={() => router.push(`/experiments/new?dataset=${datasetId}&version=${version.id}`)}
              />
            )}
            <ConfirmDialog
            title={`Archive ${version.name}?`}
            description="An archived dataset can no longer get new versions. Its revisions stay available."
            confirmLabel="Archive"
            trigger={
              <Button variant="outline" size="sm" className="max-md:h-10">
                Archive
              </Button>
            }
            onConfirm={async () => {
              await archive.mutateAsync();
            }}
          />
          </div>
        }
      />
      <StatusAnnouncer message={announcement} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <MetricCard label="Revision" value={latest ? `r${version.revision}` : "None yet"} hint={version.id === latest?.id ? "● Latest" : undefined} />
        <MetricCard label="Cases" value={version.cases.length} />
        <MetricCard label="Answerable" value={answerable} />
        <MetricCard label="Unanswerable" value={version.cases.length - answerable} />
      </div>
      {readOnly && (
        <p role="status" className="rounded-md border border-line bg-card px-3 py-2 text-fg-2">
          Viewing revision {version.revision} (read only). Open the latest to edit.{" "}
          {guard(
            (onClick) => (
              <Button variant="link" size="sm" className="h-auto p-0 max-md:h-10" onClick={onClick}>
                Open revision {latest?.revision}
              </Button>
            ),
            () => open(undefined),
          )}
        </p>
      )}

      <Tabs value={tab} onValueChange={(next) => setParams({ tab: next })} className="min-w-0">
        <TabsList>
          <TabsTrigger value="cases">Cases</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
          <TabsTrigger value="import">Import</TabsTrigger>
          <TabsTrigger value="experiments">Experiments</TabsTrigger>
        </TabsList>

        <TabsContent value="cases" className="flex flex-col gap-3">
          {!readOnly && (
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-meta text-fg-2">{dirty ? `${draftChanges} draft changes` : "No draft changes"}</p>
              <Button variant="outline" size="sm" className="max-md:h-10" disabled={!dirty} onClick={() => setEdit(null)}>
                Discard changes
              </Button>
              <Button size="sm" className="max-md:h-10" disabled={!dirty} onClick={() => setSaveOpen(true)}>
                Save as new version
              </Button>
            </div>
          )}
          {wide ? (
            <SplitPane leftSize={55} tabLabels={["Cases", "Editor"]} left={table} right={editor} />
          ) : (
            <>
              {table}
              {medium ? (
                <Sheet open={!!selected} onOpenChange={(next) => !next && closeEditor()}>
                  <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
                    <SheetHeader className="sr-only">
                      <SheetTitle>Case {selected?.case_id}</SheetTitle>
                      <SheetDescription>{readOnly ? "Read only" : "Edits stay in the draft until you save a new version."}</SheetDescription>
                    </SheetHeader>
                    <div className="px-4 pb-4">{editor}</div>
                  </SheetContent>
                </Sheet>
              ) : (
                selected && <div className="rounded-md border border-line bg-panel p-3">{editor}</div>
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="history">
          <HistoryTab
            datasetId={datasetId}
            versions={versions.data.items}
            currentId={version.id}
            compare={compare}
            onCompare={(pair) => setParams({ compare: pair?.join(",") })}
            guard={guard}
            onOpen={(id) => {
              setParams({ version: id, case: undefined, tab: "cases", compare: undefined });
            }}
          />
        </TabsContent>

        <TabsContent value="import">
          <section aria-label="Import" className="flex max-w-xl flex-col gap-3 rounded-md border border-line bg-panel p-3">
            <h2 className="text-meta font-bold text-fg">Import a file</h2>
            <p className="text-meta text-fg-2">Saves as a new version of {version.name}.</p>
            <ImportForm
              datasetId={datasetId}
              onImported={(created) => {
                setEdit(null);
                setParams({ version: created.version.id, tab: "cases", case: undefined });
              }}
            />
          </section>
        </TabsContent>

        <TabsContent value="experiments">
          {version.id ? (
            <ExperimentsTable key={version.id} datasetVersionId={version.id} />
          ) : (
            <EmptyState title="No experiments yet" description="Save the first revision, then run an experiment on it." />
          )}
        </TabsContent>
      </Tabs>

      <SaveDialog
        open={saveOpen}
        onOpenChange={setSaveOpen}
        summary={changes}
        note={note}
        onNote={setNote}
        saving={save.isPending}
        error={save.error}
        identicalRevision={identical}
        onSave={() => save.mutate()}
        onReload={async () => {
          setEdit(null);
          setSaveOpen(false);
          save.reset();
          open(undefined);
        }}
      />
    </div>
  );
}
