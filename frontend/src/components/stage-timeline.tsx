import { StatusBadge, type Status } from "@/components/status-badge";
import { cn } from "@/lib/utils";

export type Stage = { id: string; label: string; status: Status };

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
    <ol data-slot="stage-timeline" className="flex gap-2 overflow-x-auto pb-2">
      {stages.map((stage) => (
        <li key={stage.id} className="shrink-0">
          <button
            type="button"
            aria-pressed={stage.id === selectedId}
            onClick={() => onSelect(stage.id)}
            className={cn(
              "flex min-w-32 flex-col items-start gap-2 rounded-lg border border-line bg-card p-3 text-left text-body font-medium transition-colors hover:bg-raised",
              stage.id === selectedId && "border-brand",
            )}
          >
            {stage.label}
            <StatusBadge status={stage.status} />
          </button>
        </li>
      ))}
    </ol>
  );
}
