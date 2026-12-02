import { useEffect, useRef } from "react";
import { statuses, type Status } from "@/components/status-badge";
import { TILE, TILE_MARK } from "@/components/stage-timeline";
import { cn } from "@/lib/utils";

const PLACE: Partial<Record<Status, string>> = { completed: "done", running: "current", pending: "upcoming" };

/** Wizard steps drawn as the timeline tiles joined by a line: done (a button to go back), current, upcoming. */
export function Stepper({ steps, current, onSelect }: { steps: { key: string; label: string }[]; current: number; onSelect: (index: number) => void }) {
  const list = useRef<HTMLOListElement>(null);
  // Below 768 px the row scrolls inside the list; centre the current tile by scrolling only the list (scrollIntoView would also shift the overflow-hidden app shell).
  useEffect(() => {
    const tile = list.current?.querySelector<HTMLElement>('[aria-current="step"]');
    if (list.current && tile) list.current.scrollLeft = tile.offsetLeft + tile.offsetWidth / 2 - list.current.clientWidth / 2;
  }, [current]);
  return (
    <ol ref={list} tabIndex={0} aria-label="Pipeline phases" className="relative flex items-center overflow-x-auto p-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand">
      {steps.map((step, index) => {
        const status: Status = index < current ? "completed" : index === current ? "running" : "pending";
        const { Icon, style } = statuses[status];
        const tile = (
          <>
            <Icon aria-hidden="true" className={TILE_MARK} />
            <span className="px-1 text-center leading-tight text-fg">{step.label}</span>
            <span className="sr-only">{PLACE[status]}</span>
          </>
        );
        return (
          <li key={step.key} className={cn("flex shrink-0 items-center", index > 0 && "md:flex-1")}>
            {index > 0 && <span aria-hidden="true" className={cn("h-px w-2 shrink-0 md:flex-1", index <= current ? "bg-success-line" : "bg-line")} />}
            {status === "completed" ? (
              <button type="button" data-status={status} onClick={() => onSelect(index)} className={cn(TILE, style, "cursor-pointer hover:brightness-125 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand")}>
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
