import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch, json, toQuery } from "@/lib/api";
import type { PdfBox } from "@/lib/explorer";

export type Conversation = { id: string; title: string; index_variant_id: string; updated_at: string; message_count: number; last_snippet: string | null };
export type ConversationPage = { items: Conversation[]; total: number; limit: number; offset: number };

export type Box = { element_id: string; page: number; x0: number; y0: number; x1: number; y1: number };
export type Citation = {
  source_id: string;
  chunk_id: string;
  document_id: string;
  document_version_id: string;
  filename: string;
  section_path: string[];
  pages: number[];
  primary_page: number | null;
  element_refs: string[];
  bbox_frac: Box[];
  marker_spans: [number, number][];
  reference_status: "valid";
  support_status: "unverified";
  evidence_available: boolean;
};
export type CitationWarning = { source_id: string; code: "unknown_source_id"; marker_spans: [number, number][] };

export type MessageStatus = "pending" | "streaming" | "completed" | "failed" | "interrupted";
export type MessageError = { code: string; message: string; correlation_id?: string };
export type Message = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  reply_to_message_id: string | null;
  model: string | null;
  usage: Record<string, unknown> | null;
  latency_ms: Record<string, number | null> | null;
  cost: { amount: string | null; currency: string; components: Record<string, unknown> } | null;
  error: MessageError | null;
  abstained: boolean;
  citation_warnings: CitationWarning[];
  retrieval_run_id: string | null;
  created_at: string;
  completed_at: string | null;
  generation: {
    mode: "model" | "skipped_no_evidence";
    snapshot_id: string;
    model: string | null;
    prompt_version_id: string | null;
    prompt_revision: number | null;
    prompt_hash: string | null;
    config_version_id: string | null;
  } | null;
  citations: Citation[];
};

export type RetrievalSource = { source_id: string; chunk_id: string; filename: string; section_path: string[]; pages: number[]; distance: number };
export type SourceAsset = { asset_id: string; kind: string; page: number | null; url: string; available: boolean };
/** One source of a retrieval run as `GET /retrieval-runs/{id}` returns it. */
export type RunSource = Omit<RetrievalSource, "filename"> & {
  document: { id: string; filename: string; version_id: string };
  text: string;
  assets: SourceAsset[];
  images_dropped: { asset_id: string; reason: string }[];
  evidence_available: boolean;
};
export type Candidate = { rank: number; chunk_id: string; distance: number; selected?: boolean; dropped_reason?: string | null };
/** The retrieval run row of `GET /retrieval-runs/{id}`; the inspector reads the parts it shows. */
export type RetrievalRun = {
  id: string;
  query: string;
  rewritten_query: string | null;
  rewrite_status: string;
  embedding_model: string;
  embedding_tokens_estimated: number;
  metric: { name: string; semantics: string };
  top_k: number;
  score_threshold: number | null;
  candidates: Candidate[];
  selected_sources: RunSource[];
  budgets: { tokens: { used: number; limit: number }; images: { used: number; limit: number } };
  retrieval_snapshot_id: string;
};

export type SendBody = { content: string; idempotency_key: string; config_version_id?: string; answer_prompt_version_id?: string; query_rewrite_prompt_version_id?: string };

const conv = (id: string) => `/conversations/${encodeURIComponent(id)}`;

export const listConversations = (kb: string, params: { limit?: number; offset?: number } = {}) =>
  apiFetch<ConversationPage>(`/knowledge-bases/${encodeURIComponent(kb)}/conversations?${toQuery(params)}`);
export const createConversation = (kb: string, body: { title?: string; index_variant_id?: string }) =>
  apiFetch<Conversation>(`/knowledge-bases/${encodeURIComponent(kb)}/conversations`, json("POST", body));
export const renameConversation = (id: string, title: string) => apiFetch<Conversation>(conv(id), json("PATCH", { title }));
export const deleteConversation = (id: string) => apiFetch<void>(conv(id), { method: "DELETE" });
export const listMessages = (id: string, limit?: number) =>
  apiFetch<{ conversation: Conversation; items: Message[] }>(`${conv(id)}/messages?${toQuery({ limit })}`);
export const sendMessage = (id: string, body: SendBody) =>
  apiFetch<{ user_message: Message; assistant_message: Message }>(`${conv(id)}/messages`, json("POST", body));
export const retryMessage = (id: string, messageId: string) =>
  apiFetch<{ assistant_message: Message }>(`${conv(id)}/messages/${encodeURIComponent(messageId)}/retry`, { method: "POST" });
export const getRetrievalRun = (id: string) => apiFetch<RetrievalRun>(`/retrieval-runs/${encodeURIComponent(id)}`);

export type ChatEvent = { sequence: number; created_at: string } & (
  | { type: "message.created"; payload: { user_message: Message; assistant_message_id: string } }
  | { type: "retrieval"; payload: { retrieval_run_id: string; sources: RetrievalSource[] } }
  | { type: "delta"; payload: { text: string } }
  | { type: "citations"; payload: { citations: Citation[]; warnings: CitationWarning[] } }
  | { type: "final"; payload: { message: Message } }
  | { type: "error"; payload: MessageError }
);

export type StreamState = {
  last: number;
  text: string;
  status: "pending" | "streaming" | "completed" | "failed";
  runId: string | null;
  sources: RetrievalSource[];
  citations: Citation[];
  warnings: CitationWarning[];
  message: Message | null;
  error: MessageError | null;
};
export const initialStream: StreamState = { last: 0, text: "", status: "pending", runId: null, sources: [], citations: [], warnings: [], message: null, error: null };

/** Folds one event into the stream state; a replayed or out-of-order event (sequence <= last) changes nothing. */
export function applyChatEvent(state: StreamState, event: ChatEvent): StreamState {
  if (event.sequence <= state.last) return state;
  const next = { ...state, last: event.sequence };
  switch (event.type) {
    case "message.created":
      return { ...next, status: "streaming" };
    case "retrieval":
      return { ...next, status: "streaming", runId: event.payload.retrieval_run_id, sources: event.payload.sources };
    case "delta":
      return { ...next, status: "streaming", text: state.text + event.payload.text };
    case "citations":
      return { ...next, citations: event.payload.citations, warnings: event.payload.warnings };
    case "final":
      return { ...next, status: "completed", text: event.payload.message.content, message: event.payload.message };
    case "error":
      return { ...next, status: "failed", error: event.payload };
  }
}

// $1 keeps what is complete: code, closed formulas, escapes. What is left at the end is an open formula, or a lone backslash that may start one.
// An open formula stops at a blank line, so a delimiter that never closes cannot hide the rest of the answer.
const OPEN_MATH =
  /((`+|~~~)[\s\S]*?(?:\2|$)|\\\((?:(?!\n\n)[\s\S])*?\\\)|\\\[[\s\S]*?\\\]|\$\$[\s\S]*?\$\$|\\[^([])|(?:(?:\\[([]|\$\$)(?:(?!\n\n)[\s\S])*|\\)$/g;

/** While streaming, hides a formula until its closing delimiter arrives, so raw or half-typeset LaTeX never flashes. */
export function holdUnterminatedMath(text: string): string {
  return text.replace(OPEN_MATH, "$1");
}

const EVENT_TYPES = ["message.created", "retrieval", "delta", "citations", "final", "error"] as const;

/**
 * Live state of one assistant message over native EventSource (it resends Last-Event-ID itself after a drop).
 * The source is closed on `final` or `error`, otherwise the browser would reconnect forever; the message and
 * conversation queries are refetched then, because the API rows stay the truth.
 */
export function useMessageStream(conversationId: string, messageId: string, active: boolean): StreamState {
  const queryClient = useQueryClient();
  const key = `${conversationId}/${messageId}`;
  const [stream, setStream] = useState({ key, state: initialStream });

  useEffect(() => {
    if (!active) return;
    const source = new EventSource(`/api/v1/conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}/events`);
    const onEvent = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as ChatEvent;
      setStream((cur) => ({ key, state: applyChatEvent(cur.key === key ? cur.state : initialStream, event) }));
      if (event.type === "final" || event.type === "error") {
        source.close();
        void queryClient.invalidateQueries({ queryKey: ["messages", conversationId] });
        void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      }
    };
    for (const type of EVENT_TYPES) source.addEventListener(type, onEvent as EventListener);
    return () => source.close();
  }, [conversationId, messageId, key, active, queryClient]);

  return stream.key === key ? stream.state : initialStream;
}

/** Cited element boxes as PDF overlay boxes; the backend already leaves out elements without a fraction. */
export const toBoxes = ({ bbox_frac }: Pick<Citation, "bbox_frac">): PdfBox[] =>
  bbox_frac.filter((b) => [b.x0, b.y0, b.x1, b.y1].every(Number.isFinite)).map((b) => ({ id: b.element_id, page: b.page, frac: [b.x0, b.y0, b.x1, b.y1] }));
