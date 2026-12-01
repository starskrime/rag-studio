"use client";

import { X } from "lucide-react";
import { useEffect } from "react";
import { statuses, type Status } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type Toast = { id: number; text: string; tone: Status };
const AUTO_DISMISS_MS = 5000;

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  const { Icon, style } = statuses[toast.tone];
  const sticky = toast.tone === "failed";
  useEffect(() => {
    if (sticky) return;
    const timer = setTimeout(() => onDismiss(toast.id), AUTO_DISMISS_MS);
    return () => clearTimeout(timer);
  }, [sticky, toast.id, onDismiss]);
  return (
    <li className={cn("flex items-center gap-2 rounded-md border bg-card px-3 py-2 text-body shadow-lg", style)}>
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span className="flex-1 text-fg">{toast.text}</span>
      {sticky && (
        <Button type="button" variant="ghost" size="sm" aria-label="Dismiss notification" onClick={() => onDismiss(toast.id)}>
          <X aria-hidden="true" />
          Dismiss
        </Button>
      )}
    </li>
  );
}

/** Stage notifications, newest last: bottom-right on wide screens, full width at the bottom on narrow ones. Failed ones wait for Dismiss. */
export function Toasts({ toasts, onDismiss }: { toasts: Toast[]; onDismiss: (id: number) => void }) {
  return (
    <ul role="status" aria-live="polite" className="fixed inset-x-4 bottom-4 z-50 flex flex-col gap-2 md:left-auto md:w-full md:max-w-sm">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
      ))}
    </ul>
  );
}
