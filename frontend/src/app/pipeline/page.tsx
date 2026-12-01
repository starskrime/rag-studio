"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { Explorer } from "./explorer";
import { RunWizard } from "./run-wizard";

// ?run= is the explorer, anything else the run wizard; both read the URL, which Next requires to sit under Suspense.
function Pipeline() {
  const run = useSearchParams().get("run");
  return run ? <Explorer id={run} /> : <RunWizard />;
}

export default function PipelinePage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <Pipeline />
    </Suspense>
  );
}
