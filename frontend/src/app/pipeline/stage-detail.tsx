import type { ReactNode } from "react";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import type { RunStage } from "@/lib/runs";
import { listSource } from "@/lib/stage-lists";

const INSPECTOR_TITLES: Partial<Record<string, string>> = { elements: "Element inspector", chunks: "Chunk inspector" };
const COUNT_LABELS: Record<string, string> = { formula_candidates: "Formulas", by_category: "By category" };
const countLabel = (key: string) => COUNT_LABELS[key] ?? stageLabel(key);

export const stageLabel = (stage: string) => (stage.charAt(0).toUpperCase() + stage.slice(1)).replaceAll("_", " ");
const seconds = (ms: number | null) => (ms === null ? "–" : `${(ms / 1000).toFixed(1)} s`);

export function ErrorLine({ error }: { error: NonNullable<RunStage["error"]> }) {
  return (
    <p role="alert" className="text-error">
      {error.message}{" "}
      <span className="text-meta text-fg-muted">
        (correlation ID <code className="font-mono">{error.correlation_id}</code>)
      </span>
    </p>
  );
}

/** The inspector pane: the selected item (`children`), then the stage's real counts, artifacts and attempts. */
export function StageDetail({
  children,
  attempts,
  progress,
  onRetry,
  retrying,
}: {
  children?: ReactNode;
  attempts: RunStage[];
  progress?: number;
  onRetry: () => void;
  retrying: boolean;
}) {
  const latest = attempts[attempts.length - 1];
  return (
    <section aria-labelledby="stage-detail-heading" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="stage-detail-heading" className="font-bold">
          {INSPECTOR_TITLES[listSource(latest.stage, "all").kind] ?? stageLabel(latest.stage)}
        </h2>
        {latest.status === "failed" && (
          <Button size="sm" className="max-md:h-10" disabled={retrying} onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
      {children}
      {progress !== undefined && latest.status === "running" && <p className="text-fg-2">{progress} items processed so far</p>}
      {latest.counts && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-fg-2">
          {Object.entries(latest.counts).map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-fg-muted">{countLabel(key)}</dt>
              <dd>{value === null ? "unavailable" : typeof value === "number" ? value : Object.entries(value).map(([name, n]) => `${name} ${n}`).join(", ")}</dd>
            </div>
          ))}
        </dl>
      )}
      {latest.artifact_refs?.map((ref) => (
        <p key={ref.sha256} className="text-meta break-all text-fg-2">
          {ref.kind}: <code className="font-mono">{ref.path}</code> ({ref.bytes} B)
        </p>
      ))}
      <div>
        <h3 className="mb-1 text-meta font-medium text-fg-muted">Attempts</h3>
        <ul className="flex flex-col divide-y divide-line rounded-md border border-line">
          {attempts.map((row) => (
            <li key={row.id} className="flex flex-col gap-1 px-3 py-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>Attempt {row.attempt}</span>
                <span className="flex items-center gap-2">
                  <span className="text-fg-muted">{seconds(row.duration_ms)}</span>
                  <StatusBadge status={row.status} />
                </span>
              </div>
              {row.error && <ErrorLine error={row.error} />}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
