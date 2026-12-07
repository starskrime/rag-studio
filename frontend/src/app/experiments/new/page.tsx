"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Stepper } from "@/components/stepper";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { createExperiment, previewExperiment, toExperimentInput, VARIANT_FIELDS, type BuilderForm, type ExperimentDetail, type ExperimentPlan } from "@/lib/experiments";
import { listVariants } from "@/lib/index-variants";
import { hrefWithKb } from "@/lib/nav";
import { useVersionOptions } from "../use-options";
import { DatasetStep } from "./dataset-step";
import { PlanStep } from "./plan-step";
import { SettingsStep } from "./settings-step";
import { EMPTY_VARIANT, VariantsStep } from "./variants-step";

const STEPS = [
  { key: "dataset", label: "Dataset" },
  { key: "variants", label: "Variants" },
  { key: "settings", label: "Settings" },
  { key: "plan", label: "Plan" },
];
type Defaulted = "caseConcurrency" | "maxLlmCalls" | "costCeiling" | "judgePromptId" | "judgeConfigId";
/** The form as typed: the defaulted settings stay unset until the user edits them, so the default profile's values show through once loaded. */
type Draft = Omit<BuilderForm, Defaulted> & Partial<Pick<BuilderForm, Defaulted>>;

const INITIAL: Draft = {
  name: "",
  datasetId: "",
  datasetVersionId: "",
  repetitions: 1,
  includeFollowups: true,
  mode: "explicit",
  base: EMPTY_VARIANT,
  variants: [EMPTY_VARIANT],
  factors: {},
  oneFactor: "answer_prompt_version_id",
};

const variantReady = (variant: BuilderForm["base"]) => VARIANT_FIELDS.every((field) => field === "query_rewrite_prompt_version_id" || !!variant[field]);

function Builder() {
  const router = useRouter();
  const { kbId, status: kbStatus } = useSelectedKb();
  const searchParams = useSearchParams();
  // The dataset page links here with ?dataset&version so the experiment runs on the version being viewed.
  const [draft, setDraft] = useState<Draft>(() => ({ ...INITIAL, datasetId: searchParams.get("dataset") ?? "", datasetVersionId: searchParams.get("version") ?? "" }));
  const [step, setStep] = useState(0);
  const [planned, setPlanned] = useState<{ key: string; plan: ExperimentPlan } | null>(null);
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const [announcement, setAnnouncement] = useState("");

  const versions = useVersionOptions();
  const indexes = useQuery({ queryKey: ["index-variants", kbId, "ready"], queryFn: () => listVariants(kbId as string, { limit: 200 }), enabled: !!kbId });
  const { defaults } = versions;
  const form: BuilderForm = {
    ...draft,
    caseConcurrency: draft.caseConcurrency ?? Number(defaults?.case_concurrency ?? 2),
    maxLlmCalls: draft.maxLlmCalls ?? Number(defaults?.max_llm_calls ?? 500),
    costCeiling: draft.costCeiling ?? (defaults?.budget == null ? "" : String(defaults.budget)),
    judgePromptId: draft.judgePromptId ?? String(defaults?.prompt_version_id ?? ""),
    judgeConfigId: draft.judgeConfigId ?? versions.defaultConfigVersionId ?? "",
  };
  const patch = (changes: Partial<BuilderForm>) => setDraft((current) => ({ ...current, ...changes }));
  const pickers = {
    indexes: (indexes.data?.items ?? []).filter((variant) => variant.status === "ready").map((variant) => ({ id: variant.id, label: `r${variant.revision} - ${variant.embedding_model}` })),
    rewrite: versions.promptOptions("query_rewrite"),
    answer: versions.promptOptions("answer"),
    configs: versions.configOptions,
  };

  const input = toExperimentInput(form);
  const key = JSON.stringify(input);
  const plan = planned?.key === key ? planned.plan : null;
  const preview = useMutation<ExperimentPlan, ApiError>({
    mutationFn: () => previewExperiment(input),
    onSuccess: (result) => {
      setPlanned({ key, plan: result });
      setAnnouncement(`Plan ready: ${result.planned_results} planned results`);
    },
  });
  // A ref, not isPending: the mutation state reaches the button one tick after the click, so a fast double click would send twice.
  const creating = useRef(false);
  const create = useMutation<ExperimentDetail, ApiError>({
    mutationFn: () => createExperiment(input, idempotencyKey),
    onSuccess: (experiment) => router.push(hrefWithKb(`/experiments/${experiment.id}`, kbId)),
    onSettled: () => { creating.current = false; },
  });

  const settingsReady = form.name.trim() !== "" && !!form.judgePromptId && !!form.judgeConfigId && form.repetitions >= 1 && form.caseConcurrency >= 1 && form.maxLlmCalls >= 1;
  const ready = [
    !!form.datasetVersionId,
    form.mode === "explicit" ? form.variants.every(variantReady) : variantReady(form.base) && (form.mode === "one_factor" ? (form.factors[form.oneFactor] ?? []).length > 0 : Object.values(form.factors).some((ids) => ids.length > 0)),
    settingsReady,
    true,
  ];
  const failure = create.error ?? preview.error;

  function move(next: number) {
    setStep(next);
    preview.reset();
    create.reset();
  }

  const body = [
    <DatasetStep key="dataset" datasetId={form.datasetId} versionId={form.datasetVersionId} onChange={(datasetId, datasetVersionId) => patch({ datasetId, datasetVersionId })} />,
    kbStatus === "found" ? (
      <VariantsStep key="variants" form={form} patch={patch} pickers={pickers} />
    ) : kbStatus === "loading" ? (
      <Skeleton key="variants" aria-busy="true" className="h-40" />
    ) : (
      <EmptyState key="variants" title="Select a knowledge base" description="Index variants belong to one knowledge base; pick it to choose which index each variant searches." action={<Button asChild variant="outline" size="sm" className="max-md:h-10"><Link href="/knowledge-bases">Choose a knowledge base</Link></Button>} />
    ),
    <SettingsStep key="settings" form={form} patch={patch} judgePrompts={versions.promptOptions("eval_judge")} configs={versions.configOptions} />,
    <PlanStep key="plan" plan={plan} pickers={pickers} failure={failure} previewing={preview.isPending} creating={create.isPending} onPreview={() => preview.mutate()} onCreate={() => { if (creating.current) return; creating.current = true; create.mutate(); }} />,
  ][step];

  return (
    <div className="flex flex-col gap-4">
      <StatusAnnouncer message={announcement} />
      <PageHeader trail={[{ label: "Experiments", href: hrefWithKb("/experiments", kbId) }, { label: "New experiment" }]} title="New experiment" subtitle="Run several variants over one dataset version and one index" />
      <Stepper steps={STEPS} current={step} onSelect={move} />
      {versions.error && <ErrorState error={versions.error} onRetry={versions.refetch} />}
      <section aria-label={`${STEPS[step].label} step`} className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
        <h2 className="text-meta font-bold text-fg">{STEPS[step].label}</h2>
        {body}
        {step < STEPS.length - 1 && (
          <div>
            <Button className="max-md:h-10" disabled={!ready[step]} onClick={() => move(step + 1)}>Next</Button>
          </div>
        )}
      </section>
    </div>
  );
}

export default function NewExperimentPage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <Builder />
    </Suspense>
  );
}
