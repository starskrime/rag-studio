"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Explorer } from "./explorer";
import { RunWizard } from "./run-wizard";

// ?run= is the explorer, ?document= the run wizard; both read the URL, which Next requires to sit under Suspense.
function Pipeline() {
  const params = useSearchParams();
  const run = params.get("run");
  if (run) return <Explorer id={run} />;
  if (params.get("document")) return <RunWizard />;
  return (
    <EmptyState
      title="No run selected"
      description="Open a run from the Documents page to explore its pipeline."
      action={
        <Button asChild size="sm" className="max-md:h-10">
          <Link href="/documents">Go to Documents</Link>
        </Button>
      }
    />
  );
}

export default function PipelinePage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <Pipeline />
    </Suspense>
  );
}
