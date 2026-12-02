"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ExperimentsTable } from "./experiments-table";
import { MatrixPanel } from "./matrix-panel";

function Experiments() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const tab = searchParams.get("tab") === "matrix" ? "matrix" : "experiments";

  function openTab(next: string) {
    const params = new URLSearchParams(searchParams);
    if (next === "matrix") params.set("tab", "matrix");
    else params.delete("tab");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname);
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        trail={[{ label: "Experiments" }]}
        title="Experiments"
        subtitle="Compare variants on one dataset version and one index"
        actions={
          <Button asChild className="max-md:h-10">
            <Link href="/experiments/new">New experiment</Link>
          </Button>
        }
      />
      <Tabs value={tab} onValueChange={openTab}>
        <TabsList className="max-w-full justify-start overflow-x-auto">
          <TabsTrigger value="experiments">Experiments</TabsTrigger>
          <TabsTrigger value="matrix">Ingestion variants</TabsTrigger>
        </TabsList>
        <TabsContent value="experiments">
          <ExperimentsTable />
        </TabsContent>
        <TabsContent value="matrix">
          <MatrixPanel />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function ExperimentsPage() {
  return (
    <Suspense fallback={<Skeleton aria-busy="true" className="h-64" />}>
      <Experiments />
    </Suspense>
  );
}
