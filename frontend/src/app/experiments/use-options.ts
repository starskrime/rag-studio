import { useQueries, useQuery } from "@tanstack/react-query";
import type { ApiError } from "@/lib/api";
import { configKeys, listConfigVersions, listProfiles, type Effective, type Profile } from "@/lib/config";
import { listPrompts, listVersions, promptKeys, type Page, type PromptSummary } from "@/lib/prompts";

export type Option = { id: string; label: string };

/** Every prompt version (by purpose) and config version the experiment pickers offer, labelled "name rN"; `defaults` is the latest version of the default profile. */
export function useVersionOptions() {
  const promptList = useQuery<Page<PromptSummary>, ApiError>({ queryKey: promptKeys.list, queryFn: listPrompts });
  const prompts = promptList.data?.items.filter((prompt) => !prompt.archived_at) ?? [];
  const promptVersions = useQueries({ queries: prompts.map((prompt) => ({ queryKey: promptKeys.versions(prompt.id), queryFn: () => listVersions(prompt.id) })) });
  const profileList = useQuery<Page<Profile>, ApiError>({ queryKey: configKeys.profiles, queryFn: listProfiles });
  const profiles = profileList.data?.items ?? [];
  const configVersions = useQueries({ queries: profiles.map((profile) => ({ queryKey: configKeys.versions(profile.id), queryFn: () => listConfigVersions(profile.id) })) });

  const promptOptions = (purpose: string): Option[] =>
    prompts.flatMap((prompt, index) => (prompt.purpose === purpose ? (promptVersions[index].data?.items ?? []).map((version) => ({ id: version.id, label: `${prompt.name} r${version.revision}` })) : []));
  const configOptions: Option[] = profiles.flatMap((profile, index) => (configVersions[index].data?.items ?? []).map((version) => ({ id: version.id, label: `${profile.name} r${version.revision}` })));
  const defaultIndex = profiles.findIndex((profile) => profile.name === "default");
  const defaultVersion = profiles[defaultIndex] && configVersions[defaultIndex].data?.items.find((version) => version.id === profiles[defaultIndex].latest_version_id);

  return {
    promptOptions,
    configOptions,
    defaults: (defaultVersion?.effective.evaluation as Effective | undefined) ?? null,
    defaultConfigVersionId: defaultVersion?.id ?? null,
    error: promptList.error ?? profileList.error,
    refetch: () => {
      void promptList.refetch();
      void profileList.refetch();
    },
  };
}
