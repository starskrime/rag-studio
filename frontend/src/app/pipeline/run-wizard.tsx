"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { configKeys, getPath, getSchema, listConfigVersions, listProfiles, type Effective } from "@/lib/config";
import { getDocument } from "@/lib/documents";
import { hrefWithKb } from "@/lib/nav";
import { keyFor, launchRun, previewSnapshot, type LaunchInput, type Overrides, type Preview, type Prefill } from "@/lib/runs";
import { PromptVersionSelect } from "../configuration/prompt-version-select";
import { Stepper } from "@/components/stepper";
import { STAGE_DOES } from "@/lib/stages";
import { ChunkingFields } from "./chunking-fields";
import { usePartitionSample } from "@/lib/partition-sample";
import { PartitionFields } from "./partition-fields";
import { SamplePanel } from "./sample-panel";
import { ReviewStep } from "./review-step";
import { ChunkPreview } from "./chunk-preview";
import { EmbeddingModelSelect } from "./embedding-model-select";
import { FilesPhase, type Uploaded } from "./files-phase";

const SELECT = "h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50 md:h-8";
const STEPS = [
  { key: "files", label: "Files", does: STAGE_DOES.upload },
  { key: "partition", label: "Partitioning", does: STAGE_DOES.partition },
  { key: "chunking", label: "Chunking", does: STAGE_DOES.chunk },
  { key: "profile", label: "Profile and prompts", does: "Chooses the configuration version and the search-text prompt version this run is frozen with." },
  { key: "review", label: "Review and run", does: "Lists the stages that will run and the resolved snapshot, which is frozen when you start." },
];
type Outcome = { target: Uploaded; runId?: string; error?: ApiError };
const PURPOSE = "search_text";
const DEBOUNCE_MS = 400;

function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}

/** Run setup: upload files into a knowledge base (or reprocess one document), set chunking, pick the profile and prompt, preview the resolved snapshot, start one run per file. */
// seed: a past run's choices, so Rerun opens this same wizard pre-filled.
export function RunWizard({ seed }: { seed?: Prefill }) {
  const router = useRouter();
  const ids = useId();
  const params = useSearchParams();
  const { kbId, kb, status, select } = useSelectedKb();
  const doc = params.get("document") ?? "";
  const pickedVersion = params.get("version") ?? "";
  const [step, setStep] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const [pickedProfile, setPickedProfile] = useState(seed?.profileId ?? "");
  const [pickedConfig, setPickedConfig] = useState(seed?.configVersionId ?? "");
  const [pickedPrompt, setPickedPrompt] = useState(seed?.promptVersionId ?? "");
  const [overrides, setOverrides] = useState<Overrides | undefined>(seed?.overrides);
  const [announcement, setAnnouncement] = useState("");
  const [uploaded, setUploaded] = useState<Uploaded[]>([]);
  // One idempotency key per document version, so a retried Start run reaches the server as the same request.
  const keys = useRef(new Map<string, ReturnType<typeof keyFor>>());

  const detail = useQuery({ queryKey: ["document", doc], queryFn: () => getDocument(doc), enabled: !!doc });
  const profiles = useQuery({ queryKey: configKeys.profiles, queryFn: listProfiles });
  const schema = useQuery({ queryKey: configKeys.schema, queryFn: getSchema });

  const profile = profiles.data?.items.find((item) => item.id === pickedProfile) ?? profiles.data?.items[0];
  const configs = useQuery({ queryKey: configKeys.versions(profile?.id ?? ""), queryFn: () => listConfigVersions(profile?.id as string), enabled: !!profile });
  const config = configs.data?.items.find((item) => item.id === pickedConfig) ?? configs.data?.items.find((item) => item.id === profile?.latest_version_id);
  const versions = detail.data?.versions ?? [];
  const version = versions.find((item) => item.id === pickedVersion) ?? versions.reduce<(typeof versions)[number] | undefined>((a, b) => (!a || b.version_number > a.version_number ? b : a), undefined);
  const selector = schema.data?.ui_fields.find((field) => field.prompt_purpose === PURPOSE)?.path;
  const prompt = pickedPrompt || (config && selector ? (getPath(config.effective, selector) as string) : "");

  const targets: Uploaded[] = doc ? (detail.data && version ? [{ documentId: doc, versionId: version.id, filename: detail.data.filename, size: detail.data.size_bytes }] : []) : uploaded;
  const input: LaunchInput | null = targets.length && config ? { documentVersionId: targets[0].versionId, configVersionId: config.id, promptVersionIds: pickedPrompt ? { [PURPOSE]: pickedPrompt } : undefined, overrides } : null;
  const inputs = JSON.stringify(input);
  const [settled, setSettled] = useState(inputs);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(inputs), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [inputs]);
  const preview = useQuery<Preview, ApiError>({ queryKey: ["snapshot-preview", settled], queryFn: () => previewSnapshot(JSON.parse(settled) as LaunchInput), enabled: !!input && settled === inputs, retry: false });
  const settledInput = JSON.parse(settled) as LaunchInput | null;
  const sample = usePartitionSample(settledInput, step >= 1 && settled === inputs);
  const previewPending = !!input && (settled !== inputs || preview.isFetching);

  // Move focus to the phase heading on Back, Next and tile clicks, not on first render.
  const mounted = useRef(false);
  useEffect(() => {
    if (mounted.current) heading.current?.focus();
    mounted.current = true;
  }, [step]);

  const start = useMutation<Outcome[], ApiError, LaunchInput>({
    mutationFn: async (value) => {
      const outcomes: Outcome[] = [];
      for (const target of targets) {
        const own = { ...value, documentVersionId: target.versionId };
        const key = keyFor(keys.current.get(target.versionId) ?? null, own);
        keys.current.set(target.versionId, key);
        try {
          outcomes.push({ target, runId: (await launchRun(target.documentId, own, key.key)).run_id });
        } catch (error) {
          outcomes.push({ target, error: error as ApiError });
        }
      }
      return outcomes;
    },
    onSuccess: (outcomes) => {
      const started = outcomes.filter((outcome) => outcome.runId);
      setAnnouncement(`${started.length} of ${outcomes.length} runs started`);
      if (outcomes.length === 1 && started.length === 1) router.push(`/pipeline?run=${started[0].runId}`);
    },
  });

  if (status === "missing" || (status === "none" && doc)) {
    return <EmptyState title="Select a knowledge base" description="Pick a knowledge base to process a document." action={<Button asChild size="sm" className="max-md:h-10"><Link href="/knowledge-bases">Open Knowledge Bases</Link></Button>} />;
  }
  const failed = [detail, profiles, configs, schema].find((query) => query.error);
  if (failed?.error) return <ErrorState error={failed.error as ApiError} onRetry={() => void failed.refetch()} />;
  // Phase 1 changes ?kb= itself, so the knowledge base loading must not unmount the file list.
  if ((!!doc && (status === "loading" || detail.isPending)) || profiles.isPending || schema.isPending) return <Skeleton aria-busy="true" className="h-64" />;

  const blocked = !input || previewPending || !!preview.error || start.isPending;
  const invalid = preview.error?.status === 422 ? preview.error : null;

  const goTo = (index: number) => {
    setStep(index);
    setAnnouncement(`Step ${index + 1} of ${STEPS.length}: ${STEPS[index].label}`);
  };
  const resetOverrides = () => {
    if (overrides) setAnnouncement("Partition, chunking and embedding model overrides were reset");
    setOverrides(undefined);
  };
  // Each fields component returns only its own groups, so merge into what the other step set.
  const mergeOverrides = (next: Overrides) => setOverrides((previous) => ({ ...previous, ...next }));
  const fieldErrors = preview.error?.status === 422 && Array.isArray(preview.error.details) ? preview.error.details : [];
  const sampleWaiting = !input ? "a file to upload" : sample.sample?.status === "completed" ? "nothing, the sample partition is ready" : sample.sample?.status === "failed" || sample.error ? "a successful sample partition: retry it on the Partitioning step" : "the sample partition of the first 2 pages to finish";
  const waiting = step === 0 ? (targets.length ? "nothing, a file is ready" : "a file to upload") : step < 3 ? sampleWaiting : preview.error ? "a valid configuration" : previewPending ? "the configuration check" : "nothing, the configuration is valid";

  const phases = [
    doc ? (
      <p key="files" className="rounded-md bg-raised px-3 py-2">
        Reprocessing <span className="font-medium">{detail.data?.filename}</span>, version {version?.version_number}
      </p>
    ) : (
      <FilesPhase
        key="files"
        kbId={kbId}
        onSelectKb={select}
        uploaded={uploaded}
        onUploaded={(files) => {
          setUploaded(files);
          goTo(1);
        }}
        onReset={() => {
          setUploaded([]);
          start.reset();
        }}
      />
    ),
    config && schema.data && <PartitionFields key="partition" schema={schema.data} draft={{ ...config.effective, ...overrides }} errors={fieldErrors} onChange={mergeOverrides} />,
    config && schema.data && <ChunkingFields key="chunking" schema={schema.data} draft={{ ...config.effective, ...overrides }} errors={fieldErrors} onChange={mergeOverrides} />,
    <div key="profile" className="flex flex-col gap-4">
      <Field id={`${ids}-profile`} label="Configuration profile">
        <select id={`${ids}-profile`} className={SELECT} value={profile?.id ?? ""} onChange={(event) => { setPickedProfile(event.target.value); setPickedConfig(""); setPickedPrompt(""); resetOverrides(); }}>
          {profiles.data?.items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </Field>
      <Field id={`${ids}-config`} label="Configuration version">
        {configs.isPending ? (
          <Skeleton aria-busy="true" className="h-10" />
        ) : (
          <select id={`${ids}-config`} className={SELECT} value={config?.id ?? ""} onChange={(event) => { setPickedConfig(event.target.value); setPickedPrompt(""); resetOverrides(); }}>
            {configs.data?.items.map((item) => (
              <option key={item.id} value={item.id}>
                Revision {item.revision} · {item.hash.slice(0, 8)}
                {item.note ? ` · ${item.note}` : ""}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Field id={`${ids}-prompt`} label="Search-text prompt">
        {prompt ? <PromptVersionSelect id={`${ids}-prompt`} purpose={PURPOSE} value={prompt} disabled={start.isPending} onChange={setPickedPrompt} /> : <Skeleton aria-busy="true" className="h-10" />}
      </Field>
      <Field id={`${ids}-embedding`} label="Embedding model">
        {config && schema.data ? (
          <EmbeddingModelSelect
            id={`${ids}-embedding`}
            className={SELECT}
            models={schema.data.model_catalog.filter((model) => model.kind === "embedding")}
            value={String(overrides?.embedding?.model ?? (config.effective.embedding as Effective).model)}
            disabled={start.isPending}
            // The config's own model clears the override so its configured dimensions stay.
            onChange={(model) => mergeOverrides({ embedding: model === (config.effective.embedding as Effective).model ? undefined : { model, dimensions: null } })}
          />
        ) : (
          <Skeleton aria-busy="true" className="h-10" />
        )}
      </Field>
      <p className="text-meta text-fg-2">Choosing another profile or version resets the partition, chunking and embedding model settings you edited.</p>
    </div>,
    <div key="review" className="flex flex-col gap-4">
      <ReviewStep canonical={preview.data?.canonical} />
      {start.data && (
        <ul aria-label="Runs" className="flex flex-col gap-1.5">
          {start.data.map(({ target, runId, error }) => {
            const running = error?.code === "run_in_progress" ? (error.details as { run_id?: string } | null)?.run_id : undefined;
            return (
              <li key={target.versionId} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-sm bg-raised px-3 py-2">
                <span className="min-w-0 flex-1 truncate text-fg-2">{target.filename}</span>
                {runId ? (
                  <Link href={`/pipeline?run=${runId}`} className="text-brand underline">
                    Open run
                  </Link>
                ) : running ? (
                  <span role="alert" className="text-error">
                    This version already has a run in progress.{" "}
                    <Link href={`/pipeline?run=${running}`} className="underline">
                      Open the running run
                    </Link>
                  </span>
                ) : (
                  <span role="alert" className="text-error">
                    {error?.message} (correlation ID {error?.correlationId}). Start run again to retry.
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {invalid && (
        <p role="alert" className="text-error">
          {invalid.message}
        </p>
      )}
    </div>,
  ];

  const form = (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (input && !blocked && step === STEPS.length - 1) start.mutate(input);
      }}
    >
      <Stepper steps={STEPS} current={step} onSelect={goTo} />
      <section aria-labelledby={`${ids}-phase`} className="flex flex-col gap-4 rounded-md border border-line bg-panel p-4">
        <h2 id={`${ids}-phase`} ref={heading} tabIndex={-1} className="text-sm font-bold text-fg">
          {step + 1}. {STEPS[step].label}
        </h2>
        <p className="text-meta text-fg-2">
          <span className="font-medium">What this step does:</span> {STEPS[step].does}
          <br />
          <span className="font-medium">Waiting for:</span> {waiting}
        </p>
        {phases[step]}
      </section>
      <div className="flex gap-2">
        {step > 0 && (
          <Button type="button" variant="outline" className="max-md:h-10" onClick={() => goTo(step - 1)}>
            Back
          </Button>
        )}
        {step === 0 && !targets.length ? null : step < STEPS.length - 1 ? (
          <Button key="next" type="button" className="max-md:h-10" onClick={() => goTo(step + 1)}>
            Next
          </Button>
        ) : (
          // Distinct keys keep Next and Start run separate elements: a shared one flips to type=submit mid-click and submits the form.
          <Button key="start" type="submit" className="max-md:h-10" disabled={blocked}>
            {start.isPending ? "Starting run" : "Start run"}
          </Button>
        )}
      </div>
    </form>
  );

  const resolved = (
    <div className="flex min-w-0 flex-col gap-4">
    {step === 1 && config && <SamplePanel state={sample} draft={{ ...config.effective, ...overrides }} hasFile={!!input} onUpload={() => goTo(0)} />}
    {step === 2 && <ChunkPreview input={input} ready={settled === inputs} sample={sample.sample} sampleError={sample.error} onRetrySample={sample.restart} />}
    {step === 4 && <section aria-labelledby={`${ids}-snapshot`} aria-busy={previewPending} className="flex flex-col gap-2">
      <h2 id={`${ids}-snapshot`} className="font-semibold">
        Resolved snapshot
      </h2>
      {preview.data && !previewPending ? (
        <>
          <p className="text-meta text-fg-2">
            Hash <code className="font-mono">{preview.data.hash.slice(0, 16)}</code> · Index variant <code className="font-mono">{preview.data.index_variant_key ?? "none"}</code>
          </p>
          <div className="overflow-x-auto rounded-lg border border-line bg-card p-3 font-mono text-meta">
            <JsonViewer value={preview.data.canonical} />
          </div>
        </>
      ) : preview.error && !previewPending ? (
        <ErrorState error={preview.error} onRetry={() => void preview.refetch()} />
      ) : (
        <Skeleton aria-busy="true" className="h-48" />
      )}
    </section>}
    </div>
  );

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Knowledge Bases", href: "/knowledge-bases" }, { label: kb?.name ?? "Knowledge base", href: hrefWithKb("/documents", kbId) }, { label: "Pipeline", href: hrefWithKb("/pipeline", kbId) }]}
        title="Run setup"
        subtitle="Choose the file and how each ingestion stage runs; the resolved snapshot is frozen when you start."
      />
      {/* Step 1 has nothing to preview yet, so the form takes the full width. */}
      {step === 0 ? form : <SplitPane left={form} right={resolved} tabLabels={["Setup", "Previews"]} />}
      <StatusAnnouncer message={announcement} />
    </div>
  );
}
