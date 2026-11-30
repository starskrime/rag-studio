"use client";

import { Plus } from "lucide-react";
import type { ReactElement, ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { Profile } from "@/lib/config";
import type { Page } from "@/lib/prompts";
import { NewProfileDialog } from "./new-profile-dialog";

/** Profiles with their latest revision; picking one goes through `guard`, which asks first when the draft is dirty. */
export function ProfileList({
  profiles,
  selectedId,
  guard,
  onSelect,
  onCreated,
  compact = false,
  locked = false,
}: {
  profiles: { data?: Page<Profile>; error: ApiError | null; refetch: () => void };
  selectedId: string | null;
  guard: (render: (onClick?: () => void) => ReactElement, go: () => void) => ReactNode;
  onSelect: (id: string) => void;
  onCreated: (profile: Profile) => void;
  /** Phone width: a select instead of the list. A dirty draft locks it; the editor offers Discard. */
  compact?: boolean;
  locked?: boolean;
}) {
  if (profiles.error) return <ErrorState error={profiles.error} onRetry={profiles.refetch} />;
  if (!profiles.data) {
    return (
      <div aria-busy="true" className="flex flex-col gap-2">
        <Skeleton className="h-8" />
        <Skeleton className="h-8" />
      </div>
    );
  }
  const newProfile = (
    <NewProfileDialog
      onSaved={onCreated}
      disabled={locked}
      trigger={
        <Button variant="outline" size="sm" className="max-md:h-10" disabled={locked} title={locked ? "Save or discard changes first" : undefined}>
          <Plus aria-hidden="true" />
          New profile
        </Button>
      }
    />
  );
  if (profiles.data.items.length === 0) {
    return <EmptyState title="No profiles" description="Create a profile to configure the pipeline." action={newProfile} />;
  }
  if (compact) {
    return (
      <div className="flex flex-col gap-2">
        <Label htmlFor="profile-select">Profile</Label>
        <select
          id="profile-select"
          value={selectedId ?? ""}
          disabled={locked}
          title={locked ? "Save or discard changes first" : undefined}
          onChange={(event) => onSelect(event.target.value)}
          className="h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50"
        >
          <option value="" disabled>
            Select a profile
          </option>
          {profiles.data.items.map((profile) => (
            <option key={profile.id} value={profile.id}>
              {profile.name} (revision {profile.latest_revision})
            </option>
          ))}
        </select>
        {newProfile}
      </div>
    );
  }
  return (
    <nav aria-label="Profiles" className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">Profiles</h2>
        {newProfile}
      </div>
      <ul className="flex flex-col gap-1">
        {profiles.data.items.map((profile) => (
          <li key={profile.id}>
            {guard(
              (onClick) => (
                <button
                  type="button"
                  onClick={onClick}
                  aria-current={profile.id === selectedId ? "true" : undefined}
                  className="flex w-full flex-wrap items-center justify-between gap-1.5 rounded-md px-2 py-1.5 text-left hover:bg-raised aria-[current=true]:bg-nav-active aria-[current=true]:text-on-nav-active"
                >
                  <span className="truncate" title={profile.name}>
                    {profile.name}
                  </span>
                  <span className="text-meta">r{profile.latest_revision}</span>
                </button>
              ),
              () => onSelect(profile.id),
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
