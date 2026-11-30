"use client";

import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { RunWizard } from "./run-wizard";

// RunWizard reads the URL (?kb, ?document, ?version), which Next requires to sit under Suspense.
export default function PipelinePage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <RunWizard />
    </Suspense>
  );
}
