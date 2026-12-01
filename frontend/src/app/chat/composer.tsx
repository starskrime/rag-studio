"use client";

import { useQuery } from "@tanstack/react-query";
import { SlidersHorizontal } from "lucide-react";
import { useRef, useState } from "react";
import { PromptVersionSelect } from "@/app/configuration/prompt-version-select";
import { ErrorState } from "@/components/error-state";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { listProfiles } from "@/lib/config";
import type { SendBody } from "@/lib/chat";

type Settings = Pick<SendBody, "config_version_id" | "answer_prompt_version_id" | "query_rewrite_prompt_version_id">;

type Props = { busy: boolean; sending: boolean; error: ApiError | null; onSend: (body: Omit<SendBody, "idempotency_key">, key: string) => Promise<unknown> };

export function Composer({ busy, sending, error, onSend }: Props) {
  const [text, setText] = useState("");
  const [settings, setSettings] = useState<Settings>({});
  // One key per submit, reused when the same text is sent again after a network error, so the server answers once.
  const key = useRef<string | null>(null);
  const profiles = useQuery<Awaited<ReturnType<typeof listProfiles>>, ApiError>({ queryKey: ["config-profiles"], queryFn: listProfiles });
  const pick = (patch: Settings) => setSettings((cur) => ({ ...cur, ...patch }));

  const submit = async () => {
    const content = text.trim();
    if (!content || busy || sending) return;
    key.current ??= crypto.randomUUID();
    await onSend({ content, ...settings }, key.current).then(() => {
      key.current = null;
      setText("");
    }, () => undefined);
  };

  return (
    <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
      {error && <ErrorState error={error} onRetry={() => void submit()} />}
      <Textarea
        aria-label="Message"
        value={text}
        maxLength={8000}
        placeholder="Ask about this knowledge base"
        className="max-h-40 bg-card"
        onChange={(e) => { setText(e.target.value); key.current = null; }}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void submit(); } }}
      />
      <div className="flex items-center justify-between gap-2">
        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="outline" size="sm" className="max-md:h-10"><SlidersHorizontal aria-hidden="true" /> Generation settings</Button>
          </PopoverTrigger>
          <PopoverContent align="start" className="flex max-h-[70dvh] w-80 flex-col gap-3 overflow-y-auto">
            <label className="flex flex-col gap-1 text-meta text-fg-muted">
              Configuration profile
              <select
                className="h-10 rounded-lg border border-input bg-card px-2.5 md:h-8"
                value={settings.config_version_id ?? ""}
                onChange={(e) => pick({ config_version_id: e.target.value || undefined })}
              >
                <option value="">Default profile (latest)</option>
                {profiles.data?.items.map((p) => <option key={p.id} value={p.latest_version_id}>{p.name} (revision {p.latest_revision})</option>)}
              </select>
            </label>
            <fieldset className="flex flex-col gap-1 text-meta text-fg-muted">
              <legend>Answer prompt{settings.answer_prompt_version_id ? "" : " (profile default)"}</legend>
              <PromptVersionSelect id="chat-answer-prompt" purpose="answer" value={settings.answer_prompt_version_id ?? ""} disabled={false} onChange={(v) => pick({ answer_prompt_version_id: v })} />
              {settings.answer_prompt_version_id && <Button type="button" variant="link" size="sm" onClick={() => pick({ answer_prompt_version_id: undefined })}>Use the profile default</Button>}
            </fieldset>
            <fieldset className="flex flex-col gap-1 text-meta text-fg-muted">
              <legend>Query rewrite prompt{settings.query_rewrite_prompt_version_id ? "" : " (profile default)"}</legend>
              <PromptVersionSelect id="chat-rewrite-prompt" purpose="query_rewrite" value={settings.query_rewrite_prompt_version_id ?? ""} disabled={false} onChange={(v) => pick({ query_rewrite_prompt_version_id: v })} />
              {settings.query_rewrite_prompt_version_id && <Button type="button" variant="link" size="sm" onClick={() => pick({ query_rewrite_prompt_version_id: undefined })}>Use the profile default</Button>}
            </fieldset>
          </PopoverContent>
        </Popover>
        <Button type="submit" className="max-md:h-10" disabled={busy || sending || !text.trim()}>{busy ? "Answering..." : "Send"}</Button>
      </div>
    </form>
  );
}
