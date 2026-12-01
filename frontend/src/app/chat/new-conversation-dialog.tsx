"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import type { ApiError } from "@/lib/api";
import { createConversation, type Conversation } from "@/lib/chat";
import type { Variant } from "@/lib/index-variants";

const FIELD = "h-10 w-full rounded-lg border border-input bg-card px-2.5 md:h-8";

/** Title and a ready index variant (default: the one selected for chat); the variant is pinned for the whole conversation. */
export function NewConversationDialog({ kb, variants, trigger, onCreated }: { kb: string; variants: Variant[]; trigger: ReactNode; onCreated: (conversation: Conversation) => void }) {
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [picked, setPicked] = useState("");
  const variantId = picked || (variants.find((v) => v.is_chat_selected) ?? variants[0])?.id;
  const create = useMutation<Conversation, ApiError>({
    mutationFn: () => createConversation(kb, { title: title.trim() || undefined, index_variant_id: variantId }),
    onSuccess: (conversation) => {
      setOpen(false);
      setTitle("");
      onCreated(conversation);
    },
  });

  return (
    <Dialog open={open} onOpenChange={(next) => { setOpen(next); create.reset(); }}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <form onSubmit={(event) => { event.preventDefault(); create.mutate(); }} className="flex flex-col gap-3">
          <DialogHeader>
            <DialogTitle>New conversation</DialogTitle>
            <DialogDescription>The index variant stays fixed for this conversation.</DialogDescription>
          </DialogHeader>
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Title
            <input className={FIELD} value={title} maxLength={120} placeholder="New conversation" onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Index variant
            <select className={FIELD} value={variantId ?? ""} onChange={(e) => setPicked(e.target.value)}>
              {variants.map((v) => (
                <option key={v.id} value={v.id}>
                  Variant {v.revision} - {v.embedding_model} - {v.embedding_dimensions} d{v.is_chat_selected ? " (chat selection)" : ""}
                </option>
              ))}
            </select>
          </label>
          {create.error && <p role="alert" className="text-meta text-error">{create.error.message} (correlation ID {create.error.correlationId})</p>}
          <DialogFooter>
            <Button type="submit" disabled={create.isPending || !variantId}>{create.isPending ? "Creating" : "Create"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
