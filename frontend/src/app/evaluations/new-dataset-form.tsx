"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { createDataset, evalKeys, type Dataset } from "@/lib/evaluation-datasets";

/** Name a new, empty dataset; its cases are added one by one on the dataset page. */
export function NewDatasetForm({ onCreated }: { onCreated: (dataset: Dataset) => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const create = useMutation<{ dataset: Dataset }, ApiError>({
    mutationFn: () => createDataset({ name, description }),
    onSuccess: ({ dataset }) => {
      void queryClient.invalidateQueries({ queryKey: evalKeys.all });
      onCreated(dataset);
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="new-dataset-name">Name</Label>
        <Input id="new-dataset-name" required autoFocus className="max-md:h-10" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="new-dataset-description">Description</Label>
        <Textarea id="new-dataset-description" value={description} maxLength={500} onChange={(event) => setDescription(event.target.value)} />
      </div>
      {create.error && (
        <p role="alert" className="text-meta text-error">
          {create.error.message} (correlation ID {create.error.correlationId})
        </p>
      )}
      <Button type="submit" className="max-md:h-10 md:self-end" disabled={!name.trim() || create.isPending}>
        Create dataset
      </Button>
    </form>
  );
}
