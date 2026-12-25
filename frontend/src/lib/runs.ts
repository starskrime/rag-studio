import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch, json } from "@/lib/api";
import { nextDelay } from "@/lib/explorer";
import type { Effective, Json } from "@/lib/config";
import { statuses, type Status } from "@/components/status-badge";
import { stageLabel } from "@/lib/stages";

export type Run = {
  id: string;
  document_id: string;
  document_version_id: string;
  filename: string;
  version_number: number;
  snapshot_id: string;
  snapshot_hash: string;
  status: Status;
  attempt: number;
  cancel_requested: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error: { code: string; message: string; correlation_id: string } | null;
};
export type RunStage = {
  id: string;
  stage: string;
  attempt: number;
  status: Status;
  counts: Record<string, number | null | Record<string, number>> | null;
  artifact_refs: { kind: string; path: string; sha256: string; bytes: number }[] | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  error: { code: string; message: string; correlation_id: string } | null;
};
export type RunEvent = { sequence: number; type: string; payload: Record<string, unknown>; created_at: string };
export type StageProgress = { done: number; total?: number };
export type StreamState = { last: number; progress: Record<string, StageProgress> };

/** The sum of one stage's numeric counts ("unavailable" when that stage did not report one of them), so a key shared by two stages cannot mix. */
export function stageCount(stages: RunStage[], stage: string, ...keys: string[]) {
  const counts = stages.find((row) => row.stage === stage)?.counts;
  let sum = 0;
  for (const key of keys) {
    const value = counts?.[key];
    if (typeof value !== "number") return "unavailable";
    sum += value;
  }
  return sum;
}

const TERMINAL: Status[] = ["completed", "failed", "cancelled"];
export const isTerminal = (status: Status) => TERMINAL.includes(status);

const EVENT_TYPES = ["run.created", "stage.updated", "chunk.progress", "partition.phase", "run.retrying", "run.completed", "run.failed", "run.cancelled"];

const runPath = (id: string) => `/pipeline-runs/${encodeURIComponent(id)}`;
export const getRun = (id: string) => apiFetch<Run>(runPath(id));
export const getRunStages = (id: string) => apiFetch<RunStage[]>(`${runPath(id)}/stages`);
export const retryRun = (id: string) => apiFetch<Run>(`${runPath(id)}/retry`, { method: "POST" });
/** The only groups a run may override on top of its config version. */
export type Overrides = { partition?: Effective; chunking?: Effective; visual_association?: Effective; embedding?: Effective };
export type LaunchInput = { documentVersionId: string; configVersionId: string; promptVersionIds?: Record<string, string>; overrides?: Overrides };
/** The setup wizard for a past run's document version, pre-filled from its snapshot (no re-upload). */
export const rerunHref = (run: Pick<Run, "document_id" | "document_version_id" | "snapshot_id">) =>
  `/pipeline?${new URLSearchParams({ document: run.document_id, version: run.document_version_id, snapshot: run.snapshot_id })}`;

type IngestionCanonical = { config: { profile_id: string; version_id: string }; prompts: { search_text: { version_id: string } }; overrides: Record<string, Effective> | null };
/** The wizard's choices that reproduce a past run; its overrides also hold prompt pins, which the wizard sets apart, so only the overridable groups carry over. */
export type Prefill = ReturnType<typeof prefillFromSnapshot>;
export function prefillFromSnapshot(canonical: unknown) {
  const { config, prompts, overrides } = canonical as IngestionCanonical;
  const groups = Object.entries(overrides ?? {}).filter(([group]) => (["partition", "chunking", "visual_association", "embedding"] as string[]).includes(group));
  return { profileId: config.profile_id, configVersionId: config.version_id, promptVersionId: prompts.search_text.version_id, overrides: groups.length ? (Object.fromEntries(groups) as Overrides) : undefined };
}
export type Preview = { canonical: Json; hash: string; index_variant_key: string | null };

export function launchRun(docId: string, input: LaunchInput, idempotencyKey: string) {
  const request = json("POST", { document_version_id: input.documentVersionId, config_version_id: input.configVersionId, prompt_version_ids: input.promptVersionIds, overrides: input.overrides });
  return apiFetch<{ run_id: string; status: Status; snapshot_id: string }>(`/documents/${encodeURIComponent(docId)}/ingest`, {
    ...request,
    headers: { ...(request.headers as Record<string, string>), "Idempotency-Key": idempotencyKey },
  });
}
export const previewSnapshot = (input: LaunchInput) =>
  apiFetch<Preview>("/snapshots/preview", json("POST", { kind: "ingestion", document_version_id: input.documentVersionId, config_version_id: input.configVersionId, prompt_version_ids: input.promptVersionIds, overrides: input.overrides }));

/** One key per distinct input state: identical inputs keep the previous key, so a resubmit reaches the server as the same request. */
export function keyFor(previous: { inputs: string; key: string } | null, input: LaunchInput) {
  const inputs = JSON.stringify(input);
  return previous?.inputs === inputs ? previous : { inputs, key: crypto.randomUUID() };
}

export const cancelRun = (id: string) => apiFetch<Run>(`${runPath(id)}/cancel`, { method: "POST" });

/** One row per stage, the highest attempt, in the order the API listed the stages. */
export function latestPerStage(stages: RunStage[]): RunStage[] {
  const latest = new Map<string, RunStage>();
  for (const row of stages) if (row.attempt >= (latest.get(row.stage)?.attempt ?? 0)) latest.set(row.stage, row);
  return [...latest.values()];
}

/** The stages whose latest attempt changed status or attempt between two fetches; nothing on the first fetch (`prev` unknown), so a reload stays silent. */
export function stageChanges(prev: RunStage[] | undefined, next: RunStage[]) {
  if (!prev) return [];
  const before = new Map(latestPerStage(prev).map((row) => [row.stage, row]));
  return latestPerStage(next).flatMap((row) => {
    const old = before.get(row.stage);
    return old && (old.status !== row.status || old.attempt !== row.attempt) ? [{ stage: row.stage, from: old.status, to: row.status, attempt: row.attempt }] : [];
  });
}

/** Where the run stands: the first unfinished stage (else the last), how many stages are finished before it, and the header line. */
export function runProgress(rows: RunStage[]) {
  const index = rows.findIndex((row) => row.status !== "completed" && row.status !== "skipped");
  const focus = rows[index < 0 ? rows.length - 1 : index];
  const line = index < 0 ? `All ${rows.length} stages completed` : `Stage ${index + 1} of ${rows.length} · ${stageLabel(focus.stage)} ${statuses[focus.status].text.toLowerCase()}`;
  return { focus, done: index < 0 ? rows.length : index, total: rows.length, line };
}

/** Folds events into the stream state; a replayed or out-of-order event (sequence <= last) changes nothing. */
export function applyEvents(state: StreamState, events: RunEvent[]): StreamState {
  let next = state;
  for (const event of [...events].sort((a, b) => a.sequence - b.sequence)) {
    if (event.sequence <= next.last) continue;
    const { stage, done, total } = event.payload as { stage?: string; done?: number; total?: number };
    const progress = event.type === "chunk.progress" && stage && done !== undefined ? { ...next.progress, [stage]: { done, total } } : next.progress;
    next = { last: event.sequence, progress };
  }
  return next;
}

/**
 * Live progress while `active`. Stage, phase and run events refetch the run and its stages (the API rows stay the truth).
 * `setLive` reports whether the stream is up, so the caller (which must read it before this hook runs) polls and shows a reconnect badge only when it is down. Native EventSource
 * retries by itself and resends Last-Event-ID; when the browser gives up (readyState CLOSED, e.g. a 5xx) the stream is
 * reopened with a jittered backoff, and every open refetches once because a manual reopen cannot replay missed events.
 */
export function useRunStream(runId: string, active: boolean, setLive: (live: boolean) => void) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<StreamState>({ last: 0, progress: {} });

  useEffect(() => {
    if (!active) return;
    let source: EventSource;
    let timer: ReturnType<typeof setTimeout>;
    let attempt = 0;
    const refetch = () => {
      void queryClient.invalidateQueries({ queryKey: ["run", runId] });
      void queryClient.invalidateQueries({ queryKey: ["run-stages", runId] });
      void queryClient.invalidateQueries({ queryKey: ["run-history"] });
    };
    const onEvent = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as RunEvent;
      setState((current) => applyEvents(current, [event]));
      if (event.type !== "chunk.progress") refetch();
    };
    const open = () => {
      source = new EventSource(`/api/v1${runPath(runId)}/events`);
      for (const type of EVENT_TYPES) source.addEventListener(type, onEvent as EventListener);
      source.onopen = () => {
        attempt = 0;
        setLive(true);
        refetch();
      };
      source.onerror = () => {
        setLive(false);
        if (source.readyState === EventSource.CLOSED) timer = setTimeout(open, nextDelay(attempt++, Math.random()));
      };
    };
    open();
    return () => {
      clearTimeout(timer);
      source.close();
      setLive(false);
    };
  }, [runId, active, queryClient, setLive]);

  return state.progress;
}
