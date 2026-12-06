import { ChevronRight, Loader2 } from "lucide-react";
import { statuses, type Status } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export type Stage = { id: string; label: string; status: Status; line?: string };

// The mockup tile: 88 wide, radius 5, 12px mark; 56 tall so a two-line 12px label fits; shared with the setup stepper so both read as one pipeline.
export const TILE = "flex min-h-14 w-22 shrink-0 flex-col items-center justify-center gap-0.5 rounded-md border py-1 text-meta transition-colors";
export const TILE_MARK = "size-3 shrink-0";

// Tiles share the row equally (3 per row below 768, arrows hidden there since a wrapped row has no single direction); the arrows are decorative.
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
    <ol data-slot="stage-timeline" className="grid grid-cols-3 gap-3 p-1 md:flex md:gap-4">
      {stages.map((stage, index) => {
        const { text, style } = statuses[stage.status];
        const spinning = stage.status === "running";
        const Icon = spinning ? Loader2 : statuses[stage.status].Icon;
        const selected = stage.id === selectedId;
        return (
          <li key={stage.id} className="relative min-w-0 md:flex-1">
            {index > 0 && <ChevronRight aria-hidden="true" className="absolute top-5.5 -left-3.5 hidden size-3 text-fg-muted md:block" />}
            <button
              type="button"
              data-status={stage.status}
              aria-current={selected ? "step" : undefined}
              onClick={() => onSelect(stage.id)}
              className={cn(
                TILE, "w-full hover:brightness-125",
                style,
                selected && "ring-2 ring-fg ring-offset-2 ring-offset-canvas",
              )}
            >
              <Icon aria-hidden="true" className={cn(TILE_MARK, spinning && "animate-spin motion-reduce:animate-none")} />
              <span className="text-center leading-tight text-fg">{stage.label}</span>
              <span className="sr-only">{text}</span>
            </button>
            {stage.line && <p className="mt-1 truncate text-center text-meta text-fg-muted">{stage.line}</p>}
          </li>
        );
      })}
    </ol>
  );
}
