"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { apiFetch } from "@/lib/api";
import { configKeys } from "@/lib/config";
import { listPrompts, listVersions, promptKeys, type Page, type PromptSummary, type PromptVersion } from "@/lib/prompts";

const SELECT = "h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50 md:h-8";

/** Pick a prompt variant of `purpose`, then one of its versions (newest first). The config stores the version id. */
export function PromptVersionSelect({
  id,
  purpose,
  value,
  disabled,
  describedBy,
  onChange,
}: {
  id: string;
  purpose: string;
  value: string;
  disabled: boolean;
  describedBy?: string;
  onChange: (versionId: string) => void;
}) {
  const [picked, setPicked] = useState<string | null>(null);
  const prompts = useQuery<Page<PromptSummary>, ApiError>({ queryKey: promptKeys.list, queryFn: listPrompts });
  const current = useQuery<PromptVersion, ApiError>({
    queryKey: configKeys.promptVersion(value),
    queryFn: () => apiFetch<PromptVersion>(`/prompt-versions/${encodeURIComponent(value)}`),
    enabled: !!value,
  });
  const promptId = picked ?? current.data?.prompt_id ?? "";
  const versions = useQuery<Page<PromptVersion>, ApiError>({
    queryKey: promptKeys.versions(promptId),
    queryFn: () => listVersions(promptId),
    enabled: !!promptId,
  });

  if (prompts.isPending) return <Skeleton aria-busy="true" className="h-10" />;
  if (prompts.error) return <p className="text-meta text-error">Prompts failed to load: {prompts.error.message}</p>;

  // An archived variant stays listed only while it is the one in use.
  const variants = prompts.data.items.filter((prompt) => prompt.purpose === purpose && (!prompt.archived_at || prompt.id === promptId));
  const chosen = versions.data?.items.find((version) => version.id === value);

  return (
    <div className="flex flex-col gap-1.5">
      <select
        aria-label="Prompt"
        value={promptId}
        disabled={disabled}
        className={SELECT}
        onChange={(event) => {
          setPicked(event.target.value);
          const next = variants.find((prompt) => prompt.id === event.target.value);
          if (next) onChange(next.latest_version.id);
        }}
      >
        <option value="" disabled>
          Select a prompt
        </option>
        {variants.map((prompt) => (
          <option key={prompt.id} value={prompt.id}>
            {prompt.name}
            {prompt.archived_at ? " (archived)" : ""}
          </option>
        ))}
      </select>
      <select
        id={id}
        aria-label="Version"
        aria-describedby={describedBy}
        value={chosen ? value : ""}
        disabled={disabled || !versions.data}
        className={SELECT}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="" disabled>
          {versions.data ? "Select a version" : "Loading versions"}
        </option>
        {versions.data?.items.map((version) => (
          <option key={version.id} value={version.id}>
            Revision {version.revision} · {version.content_hash.slice(0, 8)}
            {version.note ? ` · ${version.note}` : ""}
          </option>
        ))}
      </select>
      <Link href="/prompts" className="text-meta text-fg-2 underline">
        Open Prompt Studio
      </Link>
    </div>
  );
}
