import { statuses } from "@/components/status-badge";
import { apiFetch } from "@/lib/api";
import type { Run, RunStage } from "@/lib/runs";

export type Snapshot = { id: string; kind: string; canonical: unknown; hash: string; created_at: string };
export type RunHistory = { items: Run[]; total: number; limit: number; offset: number };

export const getSnapshot = (id: string) => apiFetch<Snapshot>(`/snapshots/${encodeURIComponent(id)}`);
export const getRunHistory = (documentId: string) => apiFetch<RunHistory>(`/documents/${encodeURIComponent(documentId)}/runs?limit=50`);

/** The query string after applying `patch` to `search`: unrelated params stay, empty values and values equal to their default are dropped. */
export function withParams(search: string, patch: Record<string, string | undefined>, defaults: Record<string, string> = {}) {
  const params = new URLSearchParams(search);
  for (const [key, value] of Object.entries(patch)) {
    if (!value || value === defaults[key]) params.delete(key);
    else params.set(key, value);
  }
  return params.toString();
}

/** Reconnect delay in ms: exponential from 1 s, capped at 30 s, jittered into the upper half so clients spread out. */
export const nextDelay = (attempt: number, random: number) => Math.min(30_000, 1000 * 2 ** attempt) * (0.5 + random / 2);

/** The tile sub-line: `done/total` only when the stage reports both, else its duration, else its status text. Never a percentage. */
export function stageLine(row: RunStage) {
  const { done, total } = row.counts ?? {};
  if (typeof done === "number" && typeof total === "number") return `${done}/${total}`;
  return row.duration_ms === null ? statuses[row.status].text : `${(row.duration_ms / 1000).toFixed(1)} s`;
}
