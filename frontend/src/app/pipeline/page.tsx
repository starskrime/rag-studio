"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSelectedKb } from "@/hooks/use-selected-kb";
import type { ApiError } from "@/lib/api";
import { getSnapshot, type Snapshot } from "@/lib/explorer";
import { hrefWithKb } from "@/lib/nav";
import { prefillFromSnapshot } from "@/lib/runs";
import { Explorer } from "./explorer";
import { PastRuns } from "./past-runs";
import { RunWizard } from "./run-wizard";

// The runs list with New run; the wizard is opened explicitly so the landing is the history.
function RunHistory() {
  const { kbId, kb, status } = useSelectedKb();
  if (!kbId || status === "missing") {
    return <EmptyState title="Select a knowledge base" description="Pick a knowledge base to see its pipeline runs." action={<Button asChild size="sm" className="max-md:h-10"><Link href="/knowledge-bases">Open Knowledge Bases</Link></Button>} />;
  }
  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Knowledge Bases", href: "/knowledge-bases" }, { label: kb?.name ?? "Knowledge base", href: hrefWithKb("/documents", kbId) }, { label: "Pipeline" }]}
        title="Pipeline runs"
        subtitle="Every ingestion run of this knowledge base, with its frozen configuration. Open one to inspect it or rerun it with new settings."
        actions={
          <Button asChild size="sm" className="max-md:h-10">
            <Link href={hrefWithKb("/pipeline?new=1", kbId)}>New run</Link>
          </Button>
        }
      />
      <PastRuns kbId={kbId} />
    </div>
  );
}

// Rerun: the past run's snapshot seeds the same wizard, so there is one setup flow.
function Rerun({ snapshotId }: { snapshotId: string }) {
  const snapshot = useQuery<Snapshot, ApiError>({ queryKey: ["snapshot", snapshotId], queryFn: () => getSnapshot(snapshotId) });
  if (snapshot.error) return <ErrorState error={snapshot.error} onRetry={() => void snapshot.refetch()} />;
  if (!snapshot.data) return <Skeleton aria-busy="true" className="h-64" />;
  return <RunWizard seed={prefillFromSnapshot(snapshot.data.canonical)} />;
}

// All views read the URL, which Next requires to sit under Suspense.
function Pipeline() {
  const params = useSearchParams();
  const run = params.get("run");
  const snapshot = params.get("snapshot");
  if (run) return <Explorer id={run} />;
  if (snapshot) return <Rerun snapshotId={snapshot} />;
  if (params.has("new") || params.has("document")) return <RunWizard />;
  return <RunHistory />;
}

export default function PipelinePage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <Pipeline />
    </Suspense>
  );
}
