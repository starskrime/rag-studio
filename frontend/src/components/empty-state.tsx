import type { ReactNode } from "react";

export function EmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-line px-6 py-10 text-center">
      <h2 className="text-body font-semibold">{title}</h2>
      <p className="max-w-sm text-fg-2">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
