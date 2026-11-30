"use client";

import { Plus } from "lucide-react";
import type { ReactElement, ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { Page, PromptSummary, Purpose } from "@/lib/prompts";
import { NewPromptDialog } from "./new-prompt-dialog";

/** Purposes with their variants; picking one goes through `guard`, which asks first when the draft is dirty. */
export function PromptTree({
  purposes,
  prompts,
  selectedId,
  guard,
  onSelect,
  onCreated,
  compact = false,
  locked = false,
}: {
  purposes: { data?: Purpose[]; error: ApiError | null; refetch: () => void };
  prompts: { data?: Page<PromptSummary>; error: ApiError | null; refetch: () => void };
  selectedId: string | null;
  guard: (render: (onClick?: () => void) => ReactElement, go: () => void) => ReactNode;
  onSelect: (id: string) => void;
  onCreated: (prompt: PromptSummary) => void;
  /** Phone width: a select instead of the tree. A dirty draft locks it; the editor offers Discard. */
  compact?: boolean;
  locked?: boolean;
}) {
  const failed = purposes.error ?? prompts.error;
  if (failed) {
    return (
      <ErrorState
        error={failed}
        onRetry={() => {
          purposes.refetch();
          prompts.refetch();
        }}
      />
    );
  }
  if (!purposes.data || !prompts.data) {
    return (
      <div aria-busy="true" className="flex flex-col gap-2">
        {[0, 1, 2, 3].map((row) => (
          <Skeleton key={row} className="h-9" />
        ))}
      </div>
    );
  }

  if (compact) {
    const selected = prompts.data.items.find((prompt) => prompt.id === selectedId);
    const forPurpose = selected?.purpose ?? purposes.data[0]?.purpose;
    return (
      <div className="flex flex-col gap-2">
        <Label htmlFor="prompt-select">Prompt</Label>
        <select
          id="prompt-select"
          value={selectedId ?? ""}
          disabled={locked}
          title={locked ? "Save or discard changes first" : undefined}
          onChange={(event) => onSelect(event.target.value)}
          className="h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50"
        >
          <option value="" disabled>
            Select a prompt
          </option>
          {purposes.data.map((purpose) => (
            <optgroup key={purpose.purpose} label={purpose.label}>
              {prompts.data?.items
                .filter((prompt) => prompt.purpose === purpose.purpose)
                .map((prompt) => (
                  <option key={prompt.id} value={prompt.id}>
                    {prompt.name}
                    {prompt.default_version_id ? " (default)" : ""}
                    {prompt.archived_at ? " (archived)" : ""}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
        <NewPromptDialog
          purpose={forPurpose}
          onSaved={onCreated}
          trigger={
            <Button variant="outline" size="sm" className="max-md:h-10" disabled={locked}>
              <Plus aria-hidden="true" />
              New variant
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <nav aria-label="Prompts" className="flex flex-col gap-4">
      {purposes.data.map((purpose) => {
        const variants = prompts.data?.items.filter((prompt) => prompt.purpose === purpose.purpose) ?? [];
        const newVariant = (
          <NewPromptDialog
            purpose={purpose.purpose}
            onSaved={onCreated}
            trigger={
              <Button variant="outline" size="sm" className="max-md:h-10" disabled={locked} title={locked ? "Save or discard changes first" : undefined}>
                <Plus aria-hidden="true" />
                New variant
              </Button>
            }
          />
        );
        return (
          <section key={purpose.purpose} aria-label={purpose.label} className="flex flex-col gap-1.5">
            <h2 className="flex items-center justify-between gap-2 font-semibold" title={purpose.description}>
              <span className="truncate">{purpose.label}</span>
              {variants.length > 0 && newVariant}
            </h2>
            {variants.length === 0 ? (
              <EmptyState title="No variants" description={purpose.description} action={newVariant} />
            ) : (
              <ul className="flex flex-col gap-1">
                {variants.map((prompt) => (
                  <li key={prompt.id}>
                    {guard(
                      (onClick) => (
                        <button
                          type="button"
                          onClick={onClick}
                          aria-current={prompt.id === selectedId ? "true" : undefined}
                          className="flex w-full flex-wrap items-center justify-between gap-1.5 rounded-md px-2 py-1.5 text-left hover:bg-raised aria-[current=true]:bg-nav-active aria-[current=true]:text-on-nav-active max-md:min-h-10"
                        >
                          <span className="truncate" title={prompt.name}>
                            {prompt.name}
                          </span>
                          <span className="flex gap-1">
                            {prompt.default_version_id && <StatusBadge status="completed" label="Default" />}
                            {prompt.archived_at && <StatusBadge status="cancelled" label="Archived" />}
                          </span>
                        </button>
                      ),
                      () => onSelect(prompt.id),
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </nav>
  );
}
