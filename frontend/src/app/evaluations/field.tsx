import type { ReactNode } from "react";

export const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";

/** A label wrapping its control, so the two are associated without ids. */
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex min-w-0 flex-col gap-1.5 text-meta text-fg-2">
      {label}
      {children}
    </label>
  );
}
