"use client";

import type { ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge, type Status } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const statuses: Status[] = ["pending", "running", "completed", "skipped", "failed", "retrying", "cancelled"];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-body font-semibold">
        {title} <span className="font-normal text-fg-muted">Fixture data (not live)</span>
      </h2>
      {children}
    </section>
  );
}

export function Gallery() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        trail={[{ label: "Developer", href: "/dev/components" }, { label: "Components" }]}
        title="Component gallery"
        subtitle="Fixture components for visual review"
        actions={<Button variant="outline">Action</Button>}
      />
      <Section title="Metric cards">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <MetricCard label="Elements" value={148} />
          <MetricCard label="Chunks" value={62} hint="12 pending" />
          <MetricCard label="Images" value={12} />
          <MetricCard label="Tables" value={8} />
        </div>
      </Section>
      <Section title="Status badges">
        <div className="flex flex-wrap gap-2">
          {statuses.map((status) => (
            <StatusBadge key={status} status={status} />
          ))}
        </div>
      </Section>
      <Section title="Loading">
        <div className="flex flex-col gap-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-3/4" />
        </div>
      </Section>
      <Section title="Empty state">
        <EmptyState
          title="No documents yet"
          description="Upload a document to start the ingestion pipeline."
          action={<Button>Upload document</Button>}
        />
      </Section>
      <Section title="Error state">
        <ErrorState error={{ message: "Could not load documents", correlationId: "req_8f3a2c91" }} onRetry={() => {}} />
      </Section>
      <StatusAnnouncer message="Component gallery loaded" />
    </div>
  );
}
