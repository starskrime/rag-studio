"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { ChunkInspector } from "./chunk-inspector";

// The inspector reads ?tab=, ?run= and ?variant=, which Next requires to sit under Suspense.
export default function ChunkPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <ChunkInspector id={id} />
    </Suspense>
  );
}
