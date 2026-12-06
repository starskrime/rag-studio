"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, RotateCcw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type ReactElement } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { DiscardGuard } from "@/components/discard-guard";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
import { useUnsavedWarning } from "@/hooks/use-unsaved-warning";
import type { ApiError } from "@/lib/api";
import {
  configKeys,
  getSchema,
  listConfigVersions,
  listProfiles,
  resetProfile,
  saveConfigVersion,
  sameConfig,
  setPath,
  validateConfig,
  withStrategy,
  type Check,
  type ConfigSchema,
  type ConfigVersion,
  type Effective,
  type Json,
  type Profile,
} from "@/lib/config";
import type { Page } from "@/lib/prompts";
import { ComparePanel } from "./compare-panel";
import { ConfigForm } from "./config-form";
import { NewProfileDialog } from "./new-profile-dialog";
import { ProfileList } from "./profile-list";
import { VersionHistory } from "./version-history";

const VALIDATE_DEBOUNCE_MS = 400;

function ConfigurationStudio() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const profileId = searchParams.get("profile");
  const revisionParam = searchParams.get("revision");
  const comparing = searchParams.get("compare")?.split(",");
  // The draft is kept with the version it was started from, so it can never leak onto another version.
  const [edit, setEdit] = useState<{ base: string; effective: Effective } | null>(null);
  // Bumped on discard: the JSON editors keep their own text and remount to show the restored value.
  const [epoch, setEpoch] = useState(0);
  const [note, setNote] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const wide = useMediaQuery(WIDE_QUERY);
  const medium = useMediaQuery("(min-width: 768px)");

  /** Sets the given URL params (a missing value clears the key) and keeps the rest. */
  function setParams(patch: Record<string, string | undefined>) {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(patch)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    router.replace(`${pathname}?${next}`);
  }

  function select(params: { profile?: string; revision?: number }) {
    setParams({ profile: params.profile, revision: params.revision?.toString(), compare: undefined });
    setNote("");
  }

  function discard() {
    setEdit(null);
    setEpoch((value) => value + 1);
  }

  const schema = useQuery<ConfigSchema, ApiError>({ queryKey: configKeys.schema, queryFn: getSchema, staleTime: Infinity });
  const profiles = useQuery<Page<Profile>, ApiError>({ queryKey: configKeys.profiles, queryFn: listProfiles });
  const versions = useQuery<Page<ConfigVersion>, ApiError>({
    queryKey: configKeys.versions(profileId as string),
    queryFn: () => listConfigVersions(profileId as string),
    enabled: !!profileId,
  });

  const profile = profiles.data?.items.find((item) => item.id === profileId);
  // The studio opens on the first profile instead of an empty "select one" state.
  const first = profiles.data?.items[0]?.id;
  useEffect(() => {
    if (!profileId && first) setParams({ profile: first });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- setParams is a new function each render
  }, [profileId, first]);
  const latest = versions.data?.items[0];
  const version = versions.data?.items.find((item) => item.revision === Number(revisionParam)) ?? latest;
  const draft = edit && edit.base === version?.id ? edit.effective : version?.effective;
  const dirty = !!version && !!draft && !sameConfig(draft, version.effective);

  // The server owns validation: one debounced call per settled draft.
  const [settled, setSettled] = useState<Effective | undefined>(undefined);
  const draftKey = draft && JSON.stringify(draft);
  useEffect(() => {
    if (!draftKey) return;
    const timer = setTimeout(() => setSettled(JSON.parse(draftKey)), VALIDATE_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [draftKey]);
  const validation = useQuery<Check, ApiError>({
    queryKey: ["config-validate", settled],
    queryFn: () => validateConfig(settled as Effective),
    enabled: !!settled,
    placeholderData: keepPreviousData,
  });
  const check = settled && draft && sameConfig(settled, draft) && !validation.isPlaceholderData ? validation.data : undefined;

  useUnsavedWarning(dirty);

  /** Save, reset and clone end here: refresh, drop the draft, open the resulting revision. */
  function onVersion(created: ConfigVersion, verb: string) {
    void queryClient.invalidateQueries({ queryKey: configKeys.profiles });
    void queryClient.invalidateQueries({ queryKey: configKeys.versions(created.profile_id) });
    discard();
    if (created.revision === latest?.revision) {
      setAnnouncement(`No changes: identical to revision ${created.revision}`);
      return;
    }
    select({ profile: created.profile_id, revision: created.revision });
    setAnnouncement(`${verb} revision ${created.revision}`);
  }

  const save = useMutation<ConfigVersion, ApiError, void>({
    mutationFn: () =>
      saveConfigVersion(profileId as string, {
        effective: draft as Effective,
        note: note.trim() || null,
        parent_revision: latest?.revision as number,
      }),
    onSuccess: (saved) => onVersion(saved, "Saved"),
    onError: (error) => {
      if (error.code === "revision_conflict") {
        void queryClient.invalidateQueries({ queryKey: configKeys.versions(profileId as string) });
        void queryClient.invalidateQueries({ queryKey: configKeys.profiles });
      }
    },
  });

  const reset = useMutation<ConfigVersion, ApiError, void>({
    mutationFn: () => resetProfile(profileId as string),
    onSuccess: (reverted) => onVersion(reverted, "Reset to defaults as"),
  });

  function change(path: string, value: Json) {
    const effective = path === "chunking.strategy" ? withStrategy(schema.data as ConfigSchema, draft as Effective, value as string) : setPath(draft as Effective, path, value);
    setEdit({ base: (version as ConfigVersion).id, effective });
  }

  const guard = (render: (onClick?: () => void) => ReactElement, go: () => void) => (
    <DiscardGuard dirty={dirty} description="Switching away discards the edits to this configuration." onDiscard={discard} render={render} go={go} />
  );

  const canSave = dirty && !!check?.valid && !save.isPending;
  const conflict = save.error?.code === "revision_conflict";
  const saveError = save.error
    ? conflict
      ? "This profile changed since you loaded it. The history was refreshed; review it, then save again."
      : `${save.error.message} (correlation ID ${save.error.correlationId})`
    : null;

  const list = (
    <ProfileList
      profiles={profiles}
      selectedId={profileId}
      guard={guard}
      compact={!medium}
      locked={dirty}
      onSelect={(id) => select({ profile: id })}
      onCreated={(created) => {
        discard();
        select({ profile: created.id });
        setAnnouncement(`Created ${created.name}`);
      }}
    />
  );

  const failed = schema.error ?? versions.error;
  const form = !profileId ? (
    <EmptyState title="Select a profile" description="Pick a configuration profile to edit its settings." />
  ) : failed ? (
    <ErrorState error={failed} onRetry={() => (schema.error ? schema.refetch() : versions.refetch())} />
  ) : !profile || !schema.data || !version || !draft ? (
    <Skeleton aria-busy="true" className="h-64" />
  ) : (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="min-w-0 truncate text-body font-semibold" title={profile.name}>
          {profile.name} · revision {version.revision}
          {version.id !== latest?.id && " (older)"}
        </h2>
        <div className="flex flex-wrap gap-2">
          {dirty && (
            <Button variant="outline" size="sm" className="max-md:h-10" onClick={discard}>
              Discard changes
            </Button>
          )}
          <NewProfileDialog
            cloneOf={profile}
            revision={version.revision}
            disabled={dirty}
            onSaved={(created) => select({ profile: created.id })}
            trigger={
              <Button variant="outline" size="sm" className="max-md:h-10" disabled={dirty} title={dirty ? "Save or discard changes first" : undefined}>
                <Copy aria-hidden="true" />
                Clone
              </Button>
            }
          />
          <ConfirmDialog
            title={`Reset ${profile.name} to defaults?`}
            description="Appends a new revision with the default settings. The earlier revisions stay in the history; nothing is overwritten."
            confirmLabel="Reset"
            trigger={
              <Button variant="outline" size="sm" className="max-md:h-10" disabled={dirty} title={dirty ? "Save or discard changes first" : undefined}>
                <RotateCcw aria-hidden="true" />
                Reset
              </Button>
            }
            onConfirm={async () => {
              await reset.mutateAsync();
            }}
          />
        </div>
      </div>
      {reset.error && (
        <p role="alert" className="text-meta text-error">
          {reset.error.message} (correlation ID {reset.error.correlationId})
        </p>
      )}
      <ConfigForm key={`${version.id}-${epoch}`} schema={schema.data} draft={draft} check={check} onChange={change} />
      <div className="flex flex-col gap-2 rounded-lg border border-line p-3">
        <Label htmlFor="config-note">Note</Label>
        <Input id="config-note" className="max-md:h-10" value={note} maxLength={500} placeholder="What changed and why (optional)" onChange={(event) => setNote(event.target.value)} />
        {saveError && (
          <p role="alert" className="text-meta text-error">
            {saveError}
          </p>
        )}
        {dirty && check && !check.valid && <p className="text-meta text-error">Fix the {check.errors.length} highlighted {check.errors.length === 1 ? "problem" : "problems"} to save.</p>}
        <div>
          <Button className="max-md:h-10" disabled={!canSave} onClick={() => save.mutate()}>
            {save.isPending ? "Saving" : "Save new revision"}
          </Button>
        </div>
      </div>
    </div>
  );

  const compared = comparing?.length === 2 ? comparing : null;
  const pair = compared && versions.data ? versions.data.items.filter((item) => compared.includes(item.id)).sort((x, y) => x.revision - y.revision) : [];
  const history =
    profile && version && versions.data ? (
      <VersionHistory
        key={`${profile.id}-${latest?.id}`}
        versions={versions.data.items}
        currentId={version.id}
        compare={compared ? [compared[0], compared[1]] : null}
        onCompare={(ids) => setParams({ compare: ids?.join(",") })}
        onOpen={(target) => select({ profile: profile.id, revision: target.revision })}
      />
    ) : (
      <EmptyState title="No history" description="Select a profile to see its revisions." />
    );
  const comparison =
    pair.length === 2 && schema.data ? (
      <ComparePanel schema={schema.data} a={pair[0]} b={pair[1]} />
    ) : (
      <EmptyState title="Nothing to compare" description="Tick two revisions in the history." />
    );

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Pipeline Configuration" subtitle="Edit pipeline settings as immutable, versioned profiles" />
      <StatusAnnouncer message={announcement} />
      {wide ? (
        <SplitPane
          leftSize={20}
          tabLabels={["Profiles", "Editor"]}
          left={list}
          right={
            <SplitPane
              leftSize={60}
              tabLabels={["Editor", "History"]}
              left={form}
              right={
                <div className="flex flex-col gap-6">
                  {history}
                  {comparison}
                </div>
              }
            />
          }
        />
      ) : (
        <div className="flex flex-col gap-4 md:grid md:grid-cols-[16rem_minmax(0,1fr)]">
          {list}
          <Tabs defaultValue="form" className="min-w-0">
            <TabsList>
              <TabsTrigger value="form">Form</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
              <TabsTrigger value="compare">Compare</TabsTrigger>
            </TabsList>
            <TabsContent value="form">{form}</TabsContent>
            <TabsContent value="history">{history}</TabsContent>
            <TabsContent value="compare">{comparison}</TabsContent>
          </Tabs>
        </div>
      )}
    </div>
  );
}

// useSearchParams requires Suspense under the Next app router.
export default function ConfigurationPage() {
  return (
    <Suspense>
      <ConfigurationStudio />
    </Suspense>
  );
}
