import { useCallback, useEffect, useRef, useState } from "react";
import { statuses } from "@/components/status-badge";
import type { Toast } from "@/components/toasts";
import { stageChanges, type RunStage } from "@/lib/runs";
import { stageLabel } from "@/lib/stages";

const MAX_TOASTS = 3;

/** Diffs each refetch of the run's stage rows against the previous one: a screen-reader message plus a toast per changed stage. The first rows of a run stay silent. */
export function useStageNotices(runId: string, stages: RunStage[] | undefined) {
  const previous = useRef<{ runId: string; stages: RunStage[] }>(undefined);
  const nextId = useRef(0);
  const [announcement, setAnnouncement] = useState("");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((toast) => toast.id !== id)), []);

  useEffect(() => {
    if (!stages) return;
    const changes = stageChanges(previous.current?.runId === runId ? previous.current.stages : undefined, stages);
    previous.current = { runId, stages };
    if (!changes.length) return;
    const notices = changes.map(({ stage, to, attempt }) => ({ id: nextId.current++, tone: to, text: `${stageLabel(stage)} ${statuses[to].text.toLowerCase()}${attempt > 1 ? ` (attempt ${attempt})` : ""}` }));
    setAnnouncement(notices.map((notice) => notice.text).join(". "));
    setToasts((current) => {
      const all = [...current, ...notices];
      // The cap never drops a failed toast: it waits for Dismiss.
      const recent = new Set(all.filter((toast) => toast.tone !== "failed").slice(-MAX_TOASTS));
      return all.filter((toast) => toast.tone === "failed" || recent.has(toast));
    });
  }, [runId, stages]);

  return { announcement, toasts, dismiss };
}
