"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type ReactElement } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
import type { ApiError } from "@/lib/api";
import {
  archivePrompt,
  listPrompts,
  listPurposes,
  listVersions,
  previewTemplate,
  promptKeys,
  saveVersion,
  setDefault,
  type Page,
  type PreviewResult,
  type PromptSummary,
  type PromptVersion,
  type Purpose,
  type Template,
} from "@/lib/prompts";
import { NewPromptDialog } from "./new-prompt-dialog";
import { PreviewPanel } from "./preview-panel";
import { PromptTree } from "./prompt-tree";
import { TemplateEditor } from "./template-editor";
import { VersionDiff } from "./version-diff";
import { VersionHistory } from "./version-history";

const PREVIEW_DEBOUNCE_MS = 400;

function PromptStudio() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const promptId = searchParams.get("prompt");
  const versionParam = searchParams.get("version");
  // The draft is kept with the version it was started from, so it can never leak onto another version.
  const [edit, setEdit] = useState<{ base: string; template: Template } | null>(null);
  const [note, setNote] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const wide = useMediaQuery(WIDE_QUERY);
  const medium = useMediaQuery("(min-width: 768px)");
  const comparing = searchParams.get("compare")?.split(",");

  function select(params: { prompt?: string; version?: string }) {
    const next = new URLSearchParams(searchParams);
    for (const key of ["prompt", "version", "compare"]) next.delete(key);
    for (const [key, value] of Object.entries(params)) if (value) next.set(key, value);
    router.replace(`${pathname}?${next}`);
    setNote("");
  }

  function compare(pair: [string, string] | null) {
    const next = new URLSearchParams(searchParams);
    if (pair) next.set("compare", pair.join(","));
    else next.delete("compare");
    router.replace(`${pathname}?${next}`);
  }

  const purposes = useQuery<Purpose[], ApiError>({ queryKey: promptKeys.purposes, queryFn: listPurposes });
  const prompts = useQuery<Page<PromptSummary>, ApiError>({ queryKey: promptKeys.list, queryFn: listPrompts });
  const versions = useQuery<Page<PromptVersion>, ApiError>({
    queryKey: promptKeys.versions(promptId as string),
    queryFn: () => listVersions(promptId as string),
    enabled: !!promptId,
  });

  const prompt = prompts.data?.items.find((item) => item.id === promptId);
  const purpose = purposes.data?.find((item) => item.purpose === prompt?.purpose);
  const latest = versions.data?.items[0];
  const version = versions.data?.items.find((item) => item.id === versionParam) ?? latest;
  const draft = edit && edit.base === version?.id ? edit.template : version?.template;
  const dirty = !!version && !!draft && (draft.system !== version.template.system || draft.user !== version.template.user);

  // One debounced call validates and previews: the server owns the grammar.
  const [settled, setSettled] = useState<Template | undefined>(undefined);
  const system = draft?.system;
  const user = draft?.user;
  useEffect(() => {
    if (system === undefined || user === undefined) return;
    const timer = setTimeout(() => setSettled({ system, user }), PREVIEW_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [system, user]);
  const preview = useQuery<PreviewResult, ApiError>({
    queryKey: ["prompt-preview", prompt?.purpose, settled],
    queryFn: () => previewTemplate({ purpose: prompt?.purpose as string, template: settled as Template }),
    enabled: !!prompt && !!settled,
    placeholderData: keepPreviousData,
  });
  const current = settled && draft && settled.system === draft.system && settled.user === draft.user && !preview.isPlaceholderData;
  const issues = (current && preview.data?.errors) || [];

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const save = useMutation<PromptVersion, ApiError, void>({
    mutationFn: () =>
      saveVersion(promptId as string, {
        template: draft,
        parent_id: version?.id,
        note: note.trim() || null,
        expected_latest_id: latest?.id as string,
      }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: promptKeys.list });
      void queryClient.invalidateQueries({ queryKey: promptKeys.versions(saved.prompt_id) });
      setEdit(null);
      select({ prompt: saved.prompt_id, version: saved.id });
      setAnnouncement(`Saved revision ${saved.revision}`);
    },
    onError: (error) => {
      if (error.code === "revision_conflict") {
        void queryClient.invalidateQueries({ queryKey: promptKeys.versions(promptId as string) });
      }
    },
  });

  const archive = useMutation<PromptSummary, ApiError, void>({
    mutationFn: () => archivePrompt(promptId as string),
    onSuccess: (archived) => {
      void queryClient.invalidateQueries({ queryKey: promptKeys.list });
      setAnnouncement(`Archived ${archived.name}`);
    },
  });

  const restore = useMutation<PromptVersion, ApiError, PromptVersion>({
    mutationFn: (from) =>
      saveVersion(promptId as string, { restore_from_version_id: from.id, expected_latest_id: latest?.id as string }),
    onSuccess: (restored) => {
      void queryClient.invalidateQueries({ queryKey: promptKeys.list });
      void queryClient.invalidateQueries({ queryKey: promptKeys.versions(restored.prompt_id) });
      setEdit(null);
      select({ prompt: restored.prompt_id, version: restored.id });
      setAnnouncement(`Restored as revision ${restored.revision}`);
    },
  });

  const makeDefault = useMutation<unknown, ApiError, PromptVersion>({
    mutationFn: (target) => setDefault(prompt?.purpose as string, target.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: promptKeys.list });
      setAnnouncement("Default updated");
    },
  });

  /** Wraps any control that switches the selection: asks first only while the draft is dirty. */
  const guard = (render: (onClick?: () => void) => ReactElement, go: () => void) =>
    dirty ? (
      <ConfirmDialog
        trigger={render()}
        title="Discard unsaved changes?"
        description="Switching away discards the edits to this template."
        confirmLabel="Discard changes"
        onConfirm={async () => {
          setEdit(null);
          go();
        }}
      />
    ) : (
      render(go)
    );

  const canSave = !!prompt && !prompt.archived_at && dirty && !!current && !!preview.data?.valid;
  const conflict = save.error?.code === "revision_conflict";
  const saveError = save.error
    ? conflict
      ? "Someone saved a newer revision. The history was refreshed; review it, then save again."
      : `${save.error.message} (correlation ID ${save.error.correlationId})`
    : null;

  const tree = (
    <PromptTree
      purposes={purposes}
      prompts={prompts}
      selectedId={promptId}
      guard={guard}
      compact={!medium}
      locked={dirty}
      onSelect={(id) => select({ prompt: id })}
      onCreated={(created) => {
        setEdit(null);
        select({ prompt: created.id });
        setAnnouncement(`Created ${created.name}`);
      }}
    />
  );

  const center = !promptId ? (
    <EmptyState title="Select a prompt" description="Pick a variant in the tree to edit its template." />
  ) : versions.error ? (
    <ErrorState error={versions.error} onRetry={() => versions.refetch()} />
  ) : !prompt || !version || !draft ? (
    <Skeleton aria-busy="true" className="h-64" />
  ) : (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="min-w-0 truncate text-body font-semibold" title={prompt.name}>
          {prompt.name} · revision {version.revision}
          {version.id !== latest?.id && " (older)"}
        </h2>
        <div className="flex gap-2">
          {dirty && (
            <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => setEdit(null)}>
              Discard changes
            </Button>
          )}
          <NewPromptDialog
            cloneOf={prompt}
            disabled={dirty}
            onSaved={(created) => select({ prompt: created.id })}
            trigger={
              <Button variant="outline" size="sm" className="max-md:h-10" disabled={dirty} title={dirty ? "Save or discard changes first" : undefined}>
                <Copy aria-hidden="true" />
                Clone
              </Button>
            }
          />
          {!prompt.archived_at && (
            <ConfirmDialog
              title={`Archive ${prompt.name}?`}
              description="An archived variant can no longer be edited. Past runs keep their versions."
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
          )}
        </div>
      </div>
      <TemplateEditor
        draft={draft}
        onChange={(template) => setEdit({ base: version.id, template })}
        issues={issues}
        boundary={preview.data?.fixed_boundary ?? ""}
        onSave={() => save.mutate()}
        saving={save.isPending}
        canSave={canSave}
        error={saveError}
        note={note}
        onNote={setNote}
      />
    </div>
  );

  const pair = comparing?.length === 2 ? versions.data?.items.filter((item) => comparing.includes(item.id)) : undefined;
  const history =
    prompt && version && versions.data ? (
      <div className="flex flex-col gap-4">
        <VersionHistory
          key={`${prompt.id}-${latest?.id}`}
          versions={versions.data.items}
          currentId={version.id}
          compare={comparing?.length === 2 ? [comparing[0], comparing[1]] : null}
          onCompare={compare}
          onRestore={async (from) => {
            await restore.mutateAsync(from);
          }}
          onSetDefault={async (target) => {
            await makeDefault.mutateAsync(target);
          }}
          defaultVersionId={prompt.default_version_id}
        />
        {pair?.length === 2 && <VersionDiff left={pair[1]} right={pair[0]} />}
      </div>
    ) : (
      <EmptyState title="No history" description="Select a prompt to see its revisions." />
    );

  const right = !purpose ? (
    <EmptyState title="No preview" description="Select a prompt to see its variables and rendered messages." />
  ) : (
    <PreviewPanel purpose={purpose} preview={preview.data} error={preview.error} onRetry={() => preview.refetch()} />
  );

  return (
    <div className="flex flex-col gap-4">
      <PageHeader trail={[{ label: "Prompt Studio" }]} title="Prompt Studio" subtitle="Edit prompts as immutable, versioned templates" />
      <StatusAnnouncer message={announcement} />
      <StatusAnnouncer message={issues.length ? `${issues.length} template ${issues.length === 1 ? "issue" : "issues"}: ${issues[0].message}` : ""} />
      {wide ? (
        <SplitPane
          leftSize={22}
          tabLabels={["Prompts", "Editor"]}
          left={tree}
          right={
            <SplitPane
              leftSize={60}
              tabLabels={["Editor", "Preview"]}
              left={
                <div className="flex flex-col gap-6">
                  {center}
                  {history}
                </div>
              }
              right={right}
            />
          }
        />
      ) : (
        <div className="flex flex-col gap-4 md:grid md:grid-cols-[16rem_minmax(0,1fr)]">
          {tree}
          <Tabs defaultValue="editor" className="min-w-0">
            <TabsList>
              <TabsTrigger value="editor">Editor</TabsTrigger>
              <TabsTrigger value="preview">Preview</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
            </TabsList>
            <TabsContent value="editor">{center}</TabsContent>
            <TabsContent value="preview">{right}</TabsContent>
            <TabsContent value="history">{history}</TabsContent>
          </Tabs>
        </div>
      )}
    </div>
  );
}

// useSearchParams requires Suspense under the Next app router.
export default function PromptsPage() {
  return (
    <Suspense>
      <PromptStudio />
    </Suspense>
  );
}
