"use client";

import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { VectorExplorer } from "./vector-explorer";

// The explorer reads its filters from the URL, which Next requires to sit under Suspense.
export default function VectorsPage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <VectorExplorer />
    </Suspense>
  );
}
