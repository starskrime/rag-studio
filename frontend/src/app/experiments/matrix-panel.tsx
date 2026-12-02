"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { configKeys, listConfigVersions, listProfiles, type Profile } from "@/lib/config";
import { listDocuments, type DocPage } from "@/lib/documents";
import { experimentKeys, formatCost, launchMatrix, matrixPlan, type Combination, type MatrixInput, type MatrixLaunch, type MatrixPlan } from "@/lib/experiments";
import { hrefWithKb } from "@/lib/nav";
import { listPrompts, listVersions, promptKeys, type Page, type PromptSummary } from "@/lib/prompts";

type Option = { id: string; label: string };

function Choice({ legend, options, picked, onToggle }: { legend: string; options: Option[]; picked: string[]; onToggle: (id: string) => void }) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-1 rounded-md border border-line p-3">
      <legend className="px-1 text-meta font-bold text-fg">{legend}</legend>
      {options.length === 0 && <p className="text-meta text-fg-muted">Nothing to choose yet.</p>}
      {options.map((option) => (
        <label key={option.id} className="flex items-center gap-2 text-meta text-fg-2 max-md:min-h-10">
          <input type="checkbox" checked={picked.includes(option.id)} onChange={() => onToggle(option.id)} />
          <span className="truncate" title={option.label}>{option.label}</span>
        </label>
      ))}
    </fieldset>
  );
}

function ActionBadge({ action }: { action: Combination["action"] }) {
  if (action === "reuse_ready") return <StatusBadge status="completed" label="Reuse ready" />;
  if (action === "reuse_in_progress") return <StatusBadge status="running" label="Reuse in progress" />;
  return <Badge variant="outline" className="border-brand text-code-key">New</Badge>;
}

export function MatrixPanel() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { kbId, kb, status, refetch: refetchKb } = useSelectedKb();
  const [documents, setDocuments] = useState<string[]>([]);
  const [prompts, setPrompts] = useState<string[]>([]);
  const [configs, setConfigs] = useState<string[]>([]);
  const [plan, setPlan] = useState<MatrixPlan | null>(null);
  const [acknowledge, setAcknowledge] = useState(false);
  const [announcement, setAnnouncement] = useState("");

  const docs = useQuery<DocPage, ApiError>({ queryKey: ["documents", kbId, "matrix"], queryFn: () => listDocuments(kbId as string, { limit: 200 }), enabled: !!kbId });
  const promptList = useQuery<Page<PromptSummary>, ApiError>({ queryKey: promptKeys.list, queryFn: listPrompts });
  const searchPrompts = promptList.data?.items.filter((prompt) => prompt.purpose === "search_text" && !prompt.archived_at) ?? [];
  const promptVersions = useQueries({ queries: searchPrompts.map((prompt) => ({ queryKey: promptKeys.versions(prompt.id), queryFn: () => listVersions(prompt.id) })) });
  const profiles = useQuery<Page<Profile>, ApiError>({ queryKey: configKeys.profiles, queryFn: listProfiles });
  const configVersions = useQueries({ queries: (profiles.data?.items ?? []).map((profile) => ({ queryKey: configKeys.versions(profile.id), queryFn: () => listConfigVersions(profile.id) })) });

  const documentOptions: Option[] = docs.data?.items.map((doc) => ({ id: doc.latest_version.id, label: `${doc.filename} v${doc.latest_version.version_number}` })) ?? [];
  const promptOptions: Option[] = searchPrompts.flatMap((prompt, index) => (promptVersions[index].data?.items ?? []).map((version) => ({ id: version.id, label: `${prompt.name} r${version.revision}` })));
  const configOptions: Option[] = (profiles.data?.items ?? []).flatMap((profile, index) => (configVersions[index].data?.items ?? []).map((version) => ({ id: version.id, label: `${profile.name} r${version.revision}` })));
  const labelOf = (options: Option[], id: string) => options.find((option) => option.id === id)?.label ?? id;

  const input = (acknowledge_unknown_cost: boolean): MatrixInput => ({ document_version_ids: documents, search_text_prompt_version_ids: prompts, config_version_ids: configs, acknowledge_unknown_cost });
  const preview = useMutation<MatrixPlan, ApiError>({
    mutationFn: () => matrixPlan(kbId as string, input(false)),
    onSuccess: (result) => {
      setPlan(result);
      setAcknowledge(false);
      setAnnouncement(`Plan ready: ${result.combinations_total} combinations`);
    },
  });
  const launch = useMutation<MatrixLaunch, ApiError>({
    mutationFn: () => launchMatrix(kbId as string, input(acknowledge)),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: experimentKeys.all });
      const runId = result.runs.find((run) => run.run_id)?.run_id;
      if (runId) router.push(hrefWithKb(`/pipeline?run=${encodeURIComponent(runId)}`, kbId));
      else setAnnouncement("Every combination is already indexed; nothing to launch");
    },
  });

  function toggle(setter: (update: (ids: string[]) => string[]) => void, id: string) {
    setter((ids) => (ids.includes(id) ? ids.filter((value) => value !== id) : [...ids, id]));
    setPlan(null);
    preview.reset();
    launch.reset();
  }

  if (status !== "found") {
    return status === "loading" ? (
      <Skeleton aria-busy="true" className="h-40" />
    ) : (
      <EmptyState
        title={status === "error" ? "Could not load the knowledge base" : status === "none" ? "Select a knowledge base" : "Knowledge base not found"}
        description="Ingestion variants are built for the documents of one knowledge base."
        action={
          status === "error" ? (
            <Button variant="outline" size="sm" className="max-md:h-10" onClick={() => refetchKb()}>Retry</Button>
          ) : (
            <Button asChild variant="outline" size="sm" className="max-md:h-10"><Link href="/knowledge-bases">Choose a knowledge base</Link></Button>
          )
        }
      />
    );
  }

  const loadError = docs.error ?? promptList.error ?? profiles.error;
  if (loadError) return <ErrorState error={loadError} onRetry={() => { void docs.refetch(); void promptList.refetch(); void profiles.refetch(); }} />;
  const ready = documents.length > 0 && prompts.length > 0 && configs.length > 0;
  const needsAck = !!plan && plan.planned_runs > 0 && plan.estimated_cost_usd === null;
  const failure = preview.error ?? launch.error;

  return (
    <div className="flex flex-col gap-4">
      <StatusAnnouncer message={announcement} />
      <p className="text-fg-2">Build search-text prompt x config variants of <strong>{kb?.name}</strong>. Combinations that are already indexed are reused.</p>
      <div className="grid gap-3 md:grid-cols-3">
        <Choice legend="Document versions" options={documentOptions} picked={documents} onToggle={(id) => toggle(setDocuments, id)} />
        <Choice legend="Search-text prompt versions" options={promptOptions} picked={prompts} onToggle={(id) => toggle(setPrompts, id)} />
        <Choice legend="Chunk configs" options={configOptions} picked={configs} onToggle={(id) => toggle(setConfigs, id)} />
      </div>
      <div>
        <Button className="max-md:h-10" disabled={!ready || preview.isPending} onClick={() => preview.mutate()}>Preview plan</Button>
      </div>
      {failure && <ErrorState error={failure} onRetry={() => (launch.error ? launch.mutate() : preview.mutate())} />}
      {plan && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <MetricCard label="Planned runs" value={plan.planned_runs} />
            <MetricCard label="Reused" value={plan.reused} />
            <MetricCard label="In progress" value={plan.in_progress} />
            <MetricCard label="Estimated cost" value={formatCost(plan.estimated_cost_usd)} hint={plan.estimated_cost_usd === null ? undefined : plan.cost_basis} />
          </div>
          <section aria-label="Combinations" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
            <h2 className="text-meta font-bold text-fg">Combinations</h2>
            <div className="overflow-x-auto">
              <table className="w-full min-w-2xl border-separate border-spacing-y-1 text-left text-meta">
                <thead className="text-fg-muted">
                  <tr>
                    <th className="px-3 font-medium">Action</th>
                    <th className="px-3 font-medium">Prompt</th>
                    <th className="px-3 font-medium">Config</th>
                    <th className="px-3 text-right font-medium">Runs</th>
                    <th className="px-3 text-right font-medium">Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.combinations.map((combination) => (
                    <tr key={combination.index_variant_key} className="bg-raised text-fg-2">
                      <td className="rounded-l-sm px-3 py-1.5 text-code-key"><ActionBadge action={combination.action} /></td>
                      <td className="px-3">{labelOf(promptOptions, combination.search_text_prompt_version_id)}</td>
                      <td className="px-3">{labelOf(configOptions, combination.config_version_id)}</td>
                      <td className="px-3 text-right">{combination.planned_runs}</td>
                      <td className="rounded-r-sm px-3 text-right">{formatCost(combination.estimated_cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {needsAck && (
              <label className="flex items-center gap-2 text-meta text-warning max-md:min-h-10">
                <input type="checkbox" checked={acknowledge} onChange={(event) => setAcknowledge(event.target.checked)} />
                The cost cannot be estimated; launch anyway
              </label>
            )}
            <div>
              <Button className="max-md:h-10" disabled={launch.isPending || (needsAck && !acknowledge)} onClick={() => launch.mutate()}>Launch</Button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
