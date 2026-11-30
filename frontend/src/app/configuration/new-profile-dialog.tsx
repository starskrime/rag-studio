"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ApiError } from "@/lib/api";
import { cloneProfile, configKeys, createProfile, type Profile } from "@/lib/config";

const NAME_MAX = 80;

/** A new profile seeded from the defaults, or a clone of `cloneOf` at `revision`. */
export function NewProfileDialog({
  cloneOf,
  revision,
  trigger,
  disabled = false,
  onSaved,
}: {
  cloneOf?: Profile;
  revision?: number;
  trigger: ReactNode;
  disabled?: boolean;
  onSaved: (saved: Profile) => void;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");

  const save = useMutation<Profile, ApiError, void>({
    mutationFn: () => (cloneOf ? cloneProfile(cloneOf.id, { name: name.trim(), from_revision: revision as number }) : createProfile(name.trim())),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: configKeys.profiles });
      setOpen(false);
      onSaved(saved);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) {
          setName("");
          save.reset();
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild disabled={disabled}>
        {trigger}
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>{cloneOf ? `Clone ${cloneOf.name}` : "New profile"}</DialogTitle>
            <DialogDescription>
              {cloneOf ? `The clone starts from revision ${revision}.` : "The profile starts from the defaults, with the default prompt versions."}
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="profile-name">Name</Label>
            <Input id="profile-name" className="max-md:h-10" value={name} maxLength={NAME_MAX} required onChange={(event) => setName(event.target.value)} />
            <p className="text-right text-meta text-fg-muted">
              {name.length}/{NAME_MAX}
            </p>
          </div>
          {save.error && (
            <p role="alert" className="text-meta text-error">
              {save.error.message} (correlation ID {save.error.correlationId})
            </p>
          )}
          <DialogFooter>
            <Button type="submit" className="max-md:h-10" disabled={save.isPending || !name.trim()}>
              {cloneOf ? "Clone" : "Create"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
