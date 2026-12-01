import { statuses, type Status } from "@/components/status-badge";
import { TILE } from "@/components/stage-timeline";
import { cn } from "@/lib/utils";

const PLACE: Partial<Record<Status, string>> = { completed: "done", running: "current", pending: "upcoming" };

/** Wizard phases drawn as the timeline tiles: done (a button to go back), current, upcoming. */
export function Stepper({ steps, current, onSelect }: { steps: { key: string; label: string }[]; current: number; onSelect: (index: number) => void }) {
  return (
    <ol aria-label="Pipeline phases" className="flex gap-2 overflow-x-auto p-1">
      {steps.map((step, index) => {
        const status: Status = index < current ? "completed" : index === current ? "running" : "pending";
        const { Icon, style } = statuses[status];
        const tile = (
          <>
            <Icon aria-hidden="true" className="size-3.5 shrink-0" />
            <span className="px-2 text-center leading-tight text-fg">{step.label}</span>
            <span className="sr-only">{PLACE[status]}</span>
          </>
        );
        return (
          <li key={step.key} className="shrink-0">
            {status === "completed" ? (
              <button type="button" data-status={status} onClick={() => onSelect(index)} className={cn(TILE, style, "hover:brightness-125")}>
                {tile}
              </button>
            ) : (
              <div data-status={status} aria-current={status === "running" ? "step" : undefined} className={cn(TILE, style)}>
                {tile}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
