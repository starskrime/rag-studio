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
import { ApiError, createKb, updateKb, type Kb } from "@/lib/api";

const NAME_MAX = 80;
const DESCRIPTION_MAX = 500;

/** Create (no `kb`) or rename/edit (`kb`) a knowledge base. */
export function KbFormDialog({
  kb,
  trigger,
  onSaved,
}: {
  kb?: Kb;
  trigger: ReactNode;
  onSaved: (saved: Kb) => void;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const save = useMutation<Kb, ApiError, { name: string; description: string | null }>({
    mutationFn: (body) => (kb ? updateKb(kb.id, body) : createKb(body)),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ["kbs"] });
      queryClient.setQueryData(["kb", saved.id], saved);
      setOpen(false);
      onSaved(saved);
    },
  });

  const nameError = save.error?.code === "knowledge_base_name_taken" ? save.error.message : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ name: name.trim(), description: description.trim() || null });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) {
          setName(kb?.name ?? "");
          setDescription(kb?.description ?? "");
          save.reset();
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>{kb ? "Rename knowledge base" : "Create knowledge base"}</DialogTitle>
            <DialogDescription>Names are unique, ignoring case.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="kb-name">Name</Label>
            <Input
              id="kb-name"
              className="max-md:h-10"
              value={name}
              maxLength={NAME_MAX}
              required
              aria-invalid={nameError !== null}
              aria-describedby="kb-name-hint"
              onChange={(event) => setName(event.target.value)}
            />
            <p id="kb-name-hint" className="flex justify-between gap-2 text-meta text-fg-muted">
              <span className="text-error">{nameError}</span>
              <span>
                {name.length}/{NAME_MAX}
              </span>
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="kb-description">Description</Label>
            <Textarea
              id="kb-description"
              value={description}
              maxLength={DESCRIPTION_MAX}
              onChange={(event) => setDescription(event.target.value)}
            />
            <p className="text-right text-meta text-fg-muted">
              {description.length}/{DESCRIPTION_MAX}
            </p>
          </div>
          {save.error && !nameError && (
            <p role="alert" className="text-meta text-error">
              {save.error.message} (correlation ID {save.error.correlationId})
            </p>
          )}
          <DialogFooter>
            <Button type="submit" className="max-md:h-10" disabled={save.isPending || !name.trim()}>
              {kb ? "Save" : "Create"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
