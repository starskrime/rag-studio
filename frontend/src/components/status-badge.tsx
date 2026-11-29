import { Ban, Circle, CircleCheck, CircleX, LoaderCircle, RotateCw, SkipForward } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type Status = "pending" | "running" | "completed" | "skipped" | "failed" | "retrying" | "cancelled";

// Colors come from the pipeline mockup fills: completed and running are exact, the rest reuse the same family.
const statuses = {
  pending: { Icon: Circle, text: "Pending", style: "border-line bg-raised text-fg-muted" },
  running: { Icon: LoaderCircle, text: "Running", style: "border-brand bg-running-bg text-brand [&>svg]:animate-spin" },
  completed: { Icon: CircleCheck, text: "Completed", style: "border-success-line bg-success-bg text-success" },
  skipped: { Icon: SkipForward, text: "Skipped", style: "border-success-line bg-raised text-fg-2" },
  failed: { Icon: CircleX, text: "Failed", style: "border-error text-error" },
  retrying: { Icon: RotateCw, text: "Retrying", style: "border-warning text-warning" },
  cancelled: { Icon: Ban, text: "Cancelled", style: "border-line text-fg-muted" },
} satisfies Record<Status, { Icon: typeof Circle; text: string; style: string }>;

export function StatusBadge({ status, label }: { status: Status; label?: string }) {
  const { Icon, text, style } = statuses[status];
  return (
    <Badge variant="outline" data-status={status} className={cn(style)}>
      <Icon aria-hidden="true" />
      {label ?? text}
    </Badge>
  );
}
