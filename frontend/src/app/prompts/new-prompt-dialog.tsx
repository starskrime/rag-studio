"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { clonePrompt, createPrompt, promptKeys, type PromptSummary } from "@/lib/prompts";

const NAME_MAX = 80;
const DESCRIPTION_MAX = 500;

/** A new variant of `purpose` (seeded from the purpose's built-in template), or a clone of `cloneOf`'s latest version. */
export function NewPromptDialog({
  purpose,
  cloneOf,
  trigger,
  disabled = false,
  onSaved,
}: {
  purpose?: string;
  cloneOf?: PromptSummary;
  trigger: ReactNode;
  disabled?: boolean;
  onSaved: (saved: PromptSummary) => void;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const save = useMutation<PromptSummary, ApiError, void>({
    mutationFn: () =>
      cloneOf
        ? clonePrompt(cloneOf.id, { name: name.trim() })
        : createPrompt({ purpose: purpose as string, name: name.trim(), description: description.trim() || null }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: promptKeys.list });
      setOpen(false);
      onSaved(saved);
    },
  });

  const nameError = save.error?.code === "prompt_name_taken" ? save.error.message : null;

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
          setDescription("");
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
            <DialogTitle>{cloneOf ? `Clone ${cloneOf.name}` : "New variant"}</DialogTitle>
            <DialogDescription>
              {cloneOf ? "The clone starts from the latest version." : "The variant starts from the purpose's built-in template."}
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="prompt-name">Name</Label>
            <Input
              id="prompt-name"
              className="max-md:h-10"
              value={name}
              maxLength={NAME_MAX}
              required
              aria-invalid={nameError !== null}
              aria-describedby="prompt-name-hint"
              onChange={(event) => setName(event.target.value)}
            />
            <p id="prompt-name-hint" className="flex justify-between gap-2 text-meta text-fg-muted">
              <span className="text-error">{nameError}</span>
              <span>
                {name.length}/{NAME_MAX}
              </span>
            </p>
          </div>
          {!cloneOf && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="prompt-description">Description</Label>
              <Textarea
                id="prompt-description"
                value={description}
                maxLength={DESCRIPTION_MAX}
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
          )}
          {save.error && !nameError && (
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
