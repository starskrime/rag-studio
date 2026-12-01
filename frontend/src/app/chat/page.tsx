"use client";

import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { ChatPlayground } from "./chat-playground";

// The playground keeps its state in the URL, which Next requires to sit under Suspense.
export default function ChatPage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <ChatPlayground />
    </Suspense>
  );
}
