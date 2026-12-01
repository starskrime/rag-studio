import { statuses, type Status } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export type Stage = { id: string; label: string; status: Status; line?: string };

export const TILE = "flex min-h-12 min-w-22 flex-col py-1 items-center justify-center gap-0.5 rounded-md border bg-card text-meta transition-colors";

// Each tile is tinted by its status like the pipeline mockup; the glyph and a screen-reader label repeat it without color.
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
        const { Icon, text, style } = statuses[stage.status];
        const selected = stage.id === selectedId;
        return (
          <li key={stage.id} className="shrink-0">
            <button
              type="button"
              data-status={stage.status}
              aria-current={selected ? "step" : undefined}
              onClick={() => onSelect(stage.id)}
              className={cn(
                TILE, "w-22 hover:brightness-125",
                style,
                selected && "ring-2 ring-fg ring-offset-2 ring-offset-canvas",
              )}
            >
              <Icon aria-hidden="true" className="size-3.5 shrink-0" />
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
