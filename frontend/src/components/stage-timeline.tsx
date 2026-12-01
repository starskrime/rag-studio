import { Loader2 } from "lucide-react";
import { statuses, type Status } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export type Stage = { id: string; label: string; status: Status; line?: string };

// The mockup tile: 88 wide, radius 5, 12px mark; 56 tall so a two-line 12px label fits; shared with the setup stepper so both read as one pipeline.
export const TILE = "flex min-h-14 w-22 shrink-0 flex-col items-center justify-center gap-0.5 rounded-[5px] border py-1 text-meta transition-colors";
export const TILE_MARK = "size-3 shrink-0";

// A running tile spins (static under reduced motion). Each tile is tinted by its status like the pipeline mockup; the glyph and a screen-reader label repeat it without color.
export function StageTimeline({
  stages,
  selectedId,
  onSelect,
}: {
  stages: Stage[];
  selectedId?: string;
  onSelect: (id: string) => void;
}) {
  return (
    <ol data-slot="stage-timeline" className="relative flex gap-2 overflow-x-auto p-1">
      {stages.map((stage) => {
        const { text, style } = statuses[stage.status];
        const spinning = stage.status === "running";
        const Icon = spinning ? Loader2 : statuses[stage.status].Icon;
        const selected = stage.id === selectedId;
        return (
          <li key={stage.id} className="shrink-0">
            <button
              type="button"
              data-status={stage.status}
              aria-current={selected ? "step" : undefined}
              onClick={() => onSelect(stage.id)}
              className={cn(
                TILE, "hover:brightness-125",
                style,
                selected && "ring-2 ring-fg ring-offset-2 ring-offset-canvas",
              )}
            >
              <Icon aria-hidden="true" className={cn(TILE_MARK, spinning && "animate-spin motion-reduce:animate-none")} />
              <span className="text-center leading-tight text-fg">{stage.label}</span>
              <span className="sr-only">{text}</span>
            </button>
            {stage.line && <p className="mt-1 w-22 truncate text-center text-meta text-fg-muted">{stage.line}</p>}
          </li>
        );
      })}
    </ol>
  );
}
