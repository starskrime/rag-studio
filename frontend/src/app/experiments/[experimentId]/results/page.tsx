"use client";

import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { ResultsView } from "./results-view";

export default function ResultsPage() {
  return (
    <Suspense fallback={<Skeleton role="status" aria-busy="true" aria-label="Loading results" className="h-64" />}>
      <ResultsView />
    </Suspense>
  );
}
