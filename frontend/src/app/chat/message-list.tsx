"use client";

import { useEffect, useRef } from "react";
import { Markdown, type ChipInfo } from "@/components/markdown";
import { Button } from "@/components/ui/button";
import type { Message, StreamState } from "@/lib/chat";
import { cn } from "@/lib/utils";

const live = (m: Message) => m.status === "pending" || m.status === "streaming";
const ms = (value: number | null | undefined) => (value == null ? "unavailable" : `${value} ms`);

type Props = {
  messages: Message[];
  /** Live state of the streaming assistant message, if any. */
  stream: StreamState;
  activeSource: string | null;
  inspectedId: string;
  retryDisabled: boolean;
  onOpen: (messageId: string, sourceId: string) => void;
  onInspect: (messageId: string) => void;
  onRetry: (messageId: string) => void;
};

export function MessageList({ messages, stream, activeSource, inspectedId, retryDisabled, onOpen, onInspect, onRetry }: Props) {
  const end = useRef<HTMLDivElement>(null);
  const tail = messages.at(-1)?.id;
  // Follow the growing answer; no smooth scrolling, so reduced-motion needs no special case.
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [tail, stream.text]);

  return (
    <div role="log" aria-label="Conversation" className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
      {messages.map((m) => {
        if (m.role === "user") {
          return (
            <div key={m.id} className="max-w-[90%] self-end whitespace-pre-wrap break-words rounded-md bg-raised px-3 py-2 text-body text-fg">
              {m.content}
            </div>
          );
        }
        const streaming = live(m);
        const chips: Record<string, ChipInfo> = {};
        // The server list decides which chip is clickable; while streaming that is the `retrieval` event's sources.
        const accepted = streaming ? stream.sources.map((s) => ({ source_id: s.source_id, filename: s.filename, page: s.pages[0] })) : m.citations.map((c) => ({ source_id: c.source_id, filename: c.filename, page: c.primary_page }));
        for (const s of accepted) chips[s.source_id] = { label: `Source ${s.source_id}, ${s.filename}${s.page ? ` page ${s.page}` : ""}` };
        const tokens = (m.usage?.answer as { total_tokens?: number } | null | undefined)?.total_tokens;
        return (
          <article key={m.id} aria-label="Answer" className={cn("min-w-0 max-w-full rounded-md border border-line bg-card px-3 py-2 text-fg", m.id === inspectedId && "border-brand/60")}>
            {streaming && !stream.text && <p className="text-fg-muted">Searching the evidence...</p>}
            <Markdown text={streaming ? stream.text : m.content} streaming={streaming} sources={chips} activeSource={m.id === inspectedId ? activeSource : null} onOpen={(id) => onOpen(m.id, id)} />
            {m.abstained && <p className="mt-1 inline-block rounded-[3px] border border-line px-1.5 text-[10px] text-fg-2">No supporting evidence found</p>}
            {(m.status === "failed" || m.status === "interrupted") && (
              <div role="alert" className="mt-2 flex flex-wrap items-center gap-2 text-meta text-error">
                <span>{m.status === "interrupted" ? "Interrupted before the answer finished." : (m.error?.message ?? "The answer failed.")}</span>
                {m.error?.correlation_id && <code className="font-mono text-fg-muted">{m.error.correlation_id}</code>}
                <Button size="sm" variant="outline" className="max-md:h-10" disabled={retryDisabled} onClick={() => onRetry(m.id)}>Retry</Button>
              </div>
            )}
            <footer className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-fg-2">
              {m.model && <span>{m.model}</span>}
              {tokens != null && <span>{tokens} tokens</span>}
              {m.latency_ms && <span>{ms(m.latency_ms.total)}</span>}
              {!streaming && m.retrieval_run_id && (
                <Button variant="ghost" size="sm" className="h-6 px-1 text-[10px] text-brand max-md:h-10" onClick={() => onInspect(m.id)}>Inspect</Button>
              )}
            </footer>
          </article>
        );
      })}
      <div ref={end} />
    </div>
  );
}
