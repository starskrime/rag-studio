"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ApiError } from "@/lib/api";
import { type EmbeddingConnection, addConnection, connectionsKey } from "@/lib/embeddings";
import { ErrorLine } from "./add-model-dialog";

const FIELDS = [
  { key: "name", label: "Name", placeholder: "my-server", hint: "Lowercase letters, digits and dashes." },
  { key: "base_url", label: "Base URL", placeholder: "https://host:port/v1", hint: "The OpenAI-compatible API root, as the API container reaches it, without credentials or a query string." },
  { key: "model", label: "Model name", placeholder: "BAAI/bge-small-en-v1.5", hint: "The model name the server expects." },
  { key: "api_key", label: "Secret key", placeholder: "Optional", hint: "Stored on the server only; never shown again." },
] as const;

type Draft = Record<(typeof FIELDS)[number]["key"], string>;

/** Saves a connection after the server probes it; the key field is write-only. */
export function AddConnectionDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>({ name: "", base_url: "", model: "", api_key: "" });
  const add = useMutation<EmbeddingConnection, ApiError, Draft>({
    mutationFn: (body) => addConnection({ ...body, name: body.name.trim(), base_url: body.base_url.trim(), model: body.model.trim() }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: connectionsKey });
      onClose();
    },
  });

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            add.mutate(draft);
          }}
        >
          <DialogHeader>
            <DialogTitle>Connect an embedding server</DialogTitle>
            <DialogDescription>Any server with an OpenAI-compatible /embeddings endpoint. Saving sends one test request to read the vector size.</DialogDescription>
          </DialogHeader>
          {FIELDS.map((field) => (
            <div key={field.key} className="flex flex-col gap-1.5">
              <Label htmlFor={`conn-${field.key}`}>{field.label}</Label>
              <Input
                id={`conn-${field.key}`}
                type={field.key === "api_key" ? "password" : "text"}
                className="max-md:h-10"
                placeholder={field.placeholder}
                aria-describedby={`conn-${field.key}-hint`}
                value={draft[field.key]}
                onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
                autoComplete={field.key === "api_key" ? "new-password" : "off"}
              />
              <p id={`conn-${field.key}-hint`} className="text-meta text-fg-muted">
                {field.hint}
              </p>
            </div>
          ))}
          <ErrorLine error={add.error} />
          <DialogFooter>
            <Button type="submit" disabled={!draft.name.trim() || !draft.base_url.trim() || !draft.model.trim() || add.isPending}>
              {add.isPending ? "Connecting..." : "Connect"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
