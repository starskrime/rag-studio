"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { Button } from "@/components/ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMediaQuery, WIDE_QUERY } from "@/hooks/use-media-query";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { getRetrievalRun, listConversations, listMessages, retryMessage, sendMessage, useMessageStream, type ConversationPage, type Message, type RetrievalRun, type SendBody } from "@/lib/chat";
import { listVariants, type VariantPage } from "@/lib/index-variants";
import { hrefWithKb } from "@/lib/nav";
import { useUrlParams } from "@/lib/stage-lists";
import { cn } from "@/lib/utils";
import { Composer } from "./composer";
import { ConversationList } from "./conversation-list";
import { InspectorPane } from "./inspector-pane";
import { MessageList } from "./message-list";
import { SourcesPane } from "./sources-pane";

type Tab = "chat" | "sources" | "inspector";
const TAB = "rounded-md border-0 max-md:min-h-10 data-[state=active]:bg-nav-active data-[state=active]:text-on-nav-active";
const ANNOUNCE = { streaming: "Answer started", completed: "Answer complete", failed: "Answer failed", pending: "" };

export function ChatPlayground() {
  const { kbId } = useSelectedKb();
  const url = useUrlParams();
  const queryClient = useQueryClient();
  const wide = useMediaQuery(WIDE_QUERY);
  const [c, m, source] = ["c", "m", "source"].map((k) => url.get(k) ?? "");
  // A reload with ?source= below 1280 lands on the Sources tab, where the open evidence is.
  const [tab, setTab] = useState<Tab>(source ? "sources" : "chat");
  const [drawer, setDrawer] = useState(false);

  const variants = useQuery<VariantPage, ApiError>({ queryKey: ["index-variants", kbId, "picker"], queryFn: () => listVariants(kbId as string, { limit: 50 }), enabled: !!kbId });
  const conversations = useQuery<ConversationPage, ApiError>({ queryKey: ["conversations", kbId], queryFn: () => listConversations(kbId as string, { limit: 100 }), enabled: !!kbId });
  const active = conversations.data?.items.find((x) => x.id === c);
  const messages = useQuery<Awaited<ReturnType<typeof listMessages>>, ApiError>({ queryKey: ["messages", active?.id], queryFn: () => listMessages(active?.id as string, 200), enabled: !!active });

  // The newest attempt per user message; superseded failed attempts stay in the API list only.
  const newest = new Map<string, string>();
  for (const x of messages.data?.items ?? []) if (x.role === "assistant") newest.set(x.reply_to_message_id ?? x.id, x.id);
  const shown = (messages.data?.items ?? []).filter((x) => x.role === "user" || newest.get(x.reply_to_message_id ?? x.id) === x.id);
  const assistants = shown.filter((x) => x.role === "assistant");
  const liveMessage = assistants.find((x) => x.status === "pending" || x.status === "streaming");
  const inspected: Message | undefined = assistants.find((x) => x.id === m) ?? assistants.at(-1);
  const stream = useMessageStream(active?.id ?? "", liveMessage?.id ?? "", !!liveMessage);
  const runId = inspected && inspected.id === liveMessage?.id ? stream.runId : inspected?.retrieval_run_id;
  const run = useQuery<RetrievalRun, ApiError>({ queryKey: ["retrieval-run", runId], queryFn: () => getRetrievalRun(runId as string), enabled: !!runId });

  const send = useMutation<unknown, ApiError, { body: Omit<SendBody, "idempotency_key">; key: string }>({
    mutationFn: ({ body, key }) => sendMessage(active?.id as string, { ...body, idempotency_key: key }),
    onSuccess: () => {
      url.set({ m: undefined, source: undefined });
      void queryClient.invalidateQueries({ queryKey: ["messages", active?.id] });
      void queryClient.invalidateQueries({ queryKey: ["conversations", kbId] });
    },
  });
  const retry = useMutation<unknown, ApiError, string>({
    mutationFn: (id) => retryMessage(active?.id as string, id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["messages", active?.id] }),
  });

  const select = (id: string) => { url.set({ c: id, m: undefined, source: undefined }); setDrawer(false); };
  const variant = variants.data?.items.find((v) => v.id === active?.index_variant_id);
  const ready = (variants.data?.items ?? []).filter((v) => v.status === "ready");
  const streaming = !!liveMessage && stream.status !== "failed";
  const busy = !!liveMessage;
  const pill = streaming ? "Streaming" : "Ready";

  const header = (
    <PageHeader
      trail={[{ label: "Chat Playground" }]}
      title="Chat Playground"
      subtitle={variant ? `Index variant ${variant.revision} - ${variant.embedding_model} - ${variant.embedding_dimensions} d` : "Ask questions and inspect the evidence behind every answer"}
      actions={active && <span className="rounded-[5px] bg-success-bg px-2 py-1 text-[10px] text-success">● {pill}</span>}
    />
  );

  let body;
  if (!kbId) {
    body = <EmptyState title="No knowledge base selected" description="Pick a knowledge base in the selector to chat with it." action={<Link className="text-brand underline" href="/knowledge-bases">Manage knowledge bases</Link>} />;
  } else if (variants.error || conversations.error) {
    const error = (variants.error ?? conversations.error) as ApiError;
    body = <ErrorState error={error} onRetry={() => { void variants.refetch(); void conversations.refetch(); }} />;
  } else if (!variants.data || !conversations.data) {
    body = <Skeleton aria-busy="true" className="h-64" />;
  } else if (ready.length === 0 && conversations.data.items.length === 0) {
    body = <EmptyState title="No chat index yet" description="Chat needs a ready index variant. Build one from the documents, then come back." action={<Link className="text-brand underline" href={hrefWithKb("/documents/index-variants", kbId)}>Open index variants</Link>} />;
  } else {
    const list = <ConversationList kb={kbId} items={conversations.data.items} variants={ready} activeId={active?.id ?? ""} onSelect={select} onDeleted={(id) => id === c && url.set({ c: undefined, m: undefined, source: undefined })} />;
    const openSource = (messageId: string, id: string) => { url.set({ m: messageId, source: id }); setTab("sources"); };

    let chat;
    if (!active) {
      chat = <EmptyState title="Select or start a conversation" description="Pick a conversation on the left, or create a new one." />;
    } else if (messages.error) {
      chat = <ErrorState error={messages.error} onRetry={() => void messages.refetch()} />;
    } else if (!messages.data) {
      chat = <Skeleton aria-busy="true" className="h-64" />;
    } else {
      chat = (
        <div className="flex h-full min-h-0 flex-col gap-3">
          {shown.length === 0 ? (
            <div className="flex-1"><EmptyState title="Ask the first question" description="Answers cite the evidence they used; click a source chip to open the original page." /></div>
          ) : (
            <MessageList messages={shown} stream={stream} activeSource={source || null} inspectedId={inspected?.id ?? ""} retryDisabled={busy || retry.isPending} onOpen={openSource} onInspect={(id) => { url.set({ m: id }); setTab("inspector"); }} onRetry={(id) => retry.mutate(id)} />
          )}
          {retry.error && <ErrorState error={retry.error} onRetry={() => retry.reset()} />}
          <Composer busy={busy} sending={send.isPending} error={send.error} onSend={(body, key) => send.mutateAsync({ body, key })} />
        </div>
      );
    }

    // Sources and inspector read the retrieval run of the inspected answer, live or finished.
    const detail = (render: (message: Message, r: RetrievalRun) => React.ReactNode) =>
      !inspected ? <EmptyState title="Nothing to inspect yet" description="Ask a question first." /> : run.error ? <ErrorState error={run.error} onRetry={() => void run.refetch()} /> : !run.data ? <Skeleton aria-busy="true" className="h-40" /> : render(inspected, run.data);
    const sources = detail((message, r) => <SourcesPane messageId={message.id} sources={r.selected_sources} citations={message.id === liveMessage?.id ? stream.citations : message.citations} active={source} onSelect={(id) => url.set({ source: id })} />);
    const inspector = detail((message, r) => <InspectorPane message={message} run={r} />);
    const panel = "min-h-0 overflow-y-auto";

    body = wide ? (
      <div className="flex h-[calc(100dvh-11rem)] min-h-[32rem] gap-3">
        <aside aria-label="Conversations" className="w-60 shrink-0">{list}</aside>
        <ResizablePanelGroup orientation="horizontal" className="min-w-0 flex-1 rounded-lg border border-line">
          <ResizablePanel defaultSize="58%" minSize="30%" className="p-3">{chat}</ResizablePanel>
          <ResizableHandle withHandle />
          <ResizablePanel defaultSize="42%" minSize="25%" className="p-3">
            <Tabs value={tab === "inspector" ? "inspector" : "sources"} onValueChange={(v) => setTab(v as Tab)} className="h-full">
              <TabsList className="border-0">
                <TabsTrigger value="sources" className={TAB}>Sources</TabsTrigger>
                <TabsTrigger value="inspector" className={TAB}>Inspector</TabsTrigger>
              </TabsList>
              <TabsContent value="sources" className={panel}>{sources}</TabsContent>
              <TabsContent value="inspector" className={panel}>{inspector}</TabsContent>
            </Tabs>
          </ResizablePanel>
        </ResizablePanelGroup>
      </div>
    ) : (
      <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)} className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <Sheet open={drawer} onOpenChange={setDrawer}>
            <SheetTrigger asChild>
              <Button variant="outline" size="sm" className="max-md:h-10">Conversations</Button>
            </SheetTrigger>
            <SheetContent side="left" className="p-3">
              <SheetHeader className="p-0"><SheetTitle>Conversations</SheetTitle><SheetDescription className="sr-only">Pick or manage conversations</SheetDescription></SheetHeader>
              {list}
            </SheetContent>
          </Sheet>
          <TabsList className="border-0">
            {(["chat", "sources", "inspector"] as const).map((t) => <TabsTrigger key={t} value={t} className={cn(TAB, "capitalize")}>{t}</TabsTrigger>)}
          </TabsList>
        </div>
        <TabsContent value="chat" className="h-[calc(100dvh-15rem)] min-h-96 pt-3">{chat}</TabsContent>
        <TabsContent value="sources" className="pt-3">{sources}</TabsContent>
        <TabsContent value="inspector" className="pt-3">{inspector}</TabsContent>
      </Tabs>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {header}
      <StatusAnnouncer message={ANNOUNCE[stream.status]} />
      {body}
    </div>
  );
}
