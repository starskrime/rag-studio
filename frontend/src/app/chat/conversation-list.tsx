"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";
import { deleteConversation, renameConversation, type Conversation } from "@/lib/chat";
import type { Variant } from "@/lib/index-variants";
import { cn } from "@/lib/utils";
import { NewConversationDialog } from "./new-conversation-dialog";

type Props = { kb: string; items: Conversation[]; variants: Variant[]; activeId: string; onSelect: (id: string) => void; onDeleted: (id: string) => void };

export function ConversationList({ kb, items, variants, activeId, onSelect, onDeleted }: Props) {
  const queryClient = useQueryClient();
  const [renaming, setRenaming] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["conversations", kb] });
  const rename = useMutation({ mutationFn: (id: string) => renameConversation(id, title.trim()), onSuccess: () => { setRenaming(null); void refresh(); } });
  const newButton = (
    <Button size="sm" className="max-md:h-10">
      <Plus aria-hidden="true" /> New
    </Button>
  );

  return (
    <div className="flex h-full min-h-0 flex-col gap-2 rounded-md bg-panel p-2">
      <div className="flex items-center justify-between gap-2 px-1">
        <h2 className="text-meta font-bold text-fg">Conversations</h2>
        <NewConversationDialog kb={kb} variants={variants} trigger={newButton} onCreated={(c) => { void refresh(); onSelect(c.id); }} />
      </div>
      {items.length === 0 ? (
        <EmptyState title="No conversations yet" description="Start one to ask questions about this knowledge base." />
      ) : (
        <ul className="flex min-h-0 flex-col gap-1 overflow-y-auto">
          {items.map((c) => {
            const active = c.id === activeId;
            return (
              <li key={c.id} className={cn("flex items-center gap-1 rounded-[5px] pr-1", active ? "bg-nav-active text-on-nav-active" : "text-fg-2")}>
                {renaming === c.id ? (
                  <form className="flex-1 p-1" onSubmit={(e) => { e.preventDefault(); if (title.trim()) rename.mutate(c.id); }}>
                    <input
                      autoFocus
                      aria-label="Conversation title"
                      className="h-8 w-full rounded-md border border-input bg-card px-2 text-meta text-fg"
                      value={title}
                      maxLength={120}
                      onChange={(e) => setTitle(e.target.value)}
                      onKeyDown={(e) => e.key === "Escape" && setRenaming(null)}
                      onBlur={() => setRenaming(null)}
                    />
                    {rename.error && <p role="alert" className="text-meta text-error">{rename.error.message}</p>}
                  </form>
                ) : (
                  <button type="button" aria-current={active ? "true" : undefined} onClick={() => onSelect(c.id)} className="flex min-h-10 min-w-0 flex-1 items-center gap-2 rounded-[5px] px-2 text-left focus-visible:outline-2 focus-visible:outline-brand">
                    <span aria-hidden="true" className={cn("size-[7px] shrink-0 rounded-full", active ? "bg-code-key" : "bg-fg-muted")} />
                    <span className="min-w-0">
                      <span className="block truncate text-meta">{c.title}</span>
                      <span className="block truncate text-[10px] text-fg-muted">{c.message_count} messages</span>
                    </span>
                  </button>
                )}
                <Button variant="ghost" size="icon-sm" aria-label={`Rename ${c.title}`} className="max-md:size-10" onClick={() => { setTitle(c.title); setRenaming(c.id); }}>
                  <Pencil aria-hidden="true" />
                </Button>
                <ConfirmDialog
                  trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${c.title}`} className="max-md:size-10"><Trash2 aria-hidden="true" /></Button>}
                  title="Delete this conversation?"
                  description="Its messages, citations and retrieval runs are removed."
                  confirmLabel="Delete"
                  onConfirm={async () => { await deleteConversation(c.id); onDeleted(c.id); void refresh(); }}
                />
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
