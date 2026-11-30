import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { Status } from "@/components/status-badge";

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
  counts: Record<string, number> | null;
  artifact_refs: { kind: string; path: string; sha256: string; bytes: number }[] | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  error: { code: string; message: string; correlation_id: string } | null;
};
export type RunEvent = { sequence: number; type: string; payload: Record<string, unknown>; created_at: string };
export type StreamState = { last: number; progress: Record<string, number> };

const TERMINAL: Status[] = ["completed", "failed", "cancelled"];
export const isTerminal = (status: Status) => TERMINAL.includes(status);

const EVENT_TYPES = ["run.created", "stage.updated", "chunk.progress", "run.retrying", "run.completed", "run.failed", "run.cancelled"];

const runPath = (id: string) => `/pipeline-runs/${encodeURIComponent(id)}`;
export const getRun = (id: string) => apiFetch<Run>(runPath(id));
export const getRunStages = (id: string) => apiFetch<RunStage[]>(`${runPath(id)}/stages`);
export const retryRun = (id: string) => apiFetch<Run>(`${runPath(id)}/retry`, { method: "POST" });
export const cancelRun = (id: string) => apiFetch<Run>(`${runPath(id)}/cancel`, { method: "POST" });

/** One row per stage, the highest attempt, in the order the API listed the stages. */
export function latestPerStage(stages: RunStage[]): RunStage[] {
  const latest = new Map<string, RunStage>();
  for (const row of stages) if (row.attempt >= (latest.get(row.stage)?.attempt ?? 0)) latest.set(row.stage, row);
  return [...latest.values()];
}

/** Folds events into the stream state; a replayed or out-of-order event (sequence <= last) changes nothing. */
export function applyEvents(state: StreamState, events: RunEvent[]): StreamState {
  let next = state;
  for (const event of [...events].sort((a, b) => a.sequence - b.sequence)) {
    if (event.sequence <= next.last) continue;
    const { stage, done } = event.payload as { stage?: string; done?: number };
    const progress = event.type === "chunk.progress" && stage && done !== undefined ? { ...next.progress, [stage]: done } : next.progress;
    next = { last: event.sequence, progress };
  }
  return next;
}

/**
 * Live progress while `active`. Stage and run events refetch the run and its stages (the API rows stay the truth);
 * `onOpenChange` tells the caller whether the stream is up, so it polls only while it is not.
 */
export function useRunStream(runId: string, active: boolean, onOpenChange: (open: boolean) => void) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<StreamState>({ last: 0, progress: {} });

  useEffect(() => {
    if (!active) return;
    const source = new EventSource(`/api/v1${runPath(runId)}/events`);
    const onEvent = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as RunEvent;
      setState((current) => applyEvents(current, [event]));
      if (event.type !== "chunk.progress") {
        void queryClient.invalidateQueries({ queryKey: ["run", runId] });
        void queryClient.invalidateQueries({ queryKey: ["run-stages", runId] });
      }
    };
    for (const type of EVENT_TYPES) source.addEventListener(type, onEvent as EventListener);
    source.onopen = () => onOpenChange(true);
    source.onerror = () => onOpenChange(false);
    return () => {
      source.close();
      onOpenChange(false);
    };
  }, [runId, active, queryClient, onOpenChange]);

  return state.progress;
}
