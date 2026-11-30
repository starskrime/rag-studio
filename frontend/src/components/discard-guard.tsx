"use client";

import type { ReactElement } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";

/** Wraps a control that switches the selection: asks first only while the draft is dirty; otherwise `render` gets `go`. */
export function DiscardGuard({
  dirty,
  description,
  onDiscard,
  render,
  go,
}: {
  dirty: boolean;
  description: string;
  onDiscard: () => void;
  render: (onClick?: () => void) => ReactElement;
  go: () => void;
}) {
  return dirty ? (
    <ConfirmDialog
      trigger={render()}
      title="Discard unsaved changes?"
      description={description}
      confirmLabel="Discard changes"
      onConfirm={async () => {
        onDiscard();
        go();
      }}
    />
  ) : (
    render(go)
  );
}
