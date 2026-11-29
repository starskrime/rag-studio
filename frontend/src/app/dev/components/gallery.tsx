"use client";

import { useState, type ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState } from "@/components/error-state";
import { JsonViewer } from "@/components/json-viewer";
import { MetricCard } from "@/components/metric-card";
import { PageHeader } from "@/components/page-header";
import { SplitPane } from "@/components/split-pane";
import { StageTimeline, type Stage } from "@/components/stage-timeline";
import { StatusAnnouncer } from "@/components/status-announcer";
import { StatusBadge, type Status } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const statuses: Status[] = ["pending", "running", "completed", "skipped", "failed", "retrying", "cancelled"];

const stages: Stage[] = [
  { id: "parse", label: "Parse", status: "completed" },
  { id: "chunk", label: "Chunk", status: "running" },
  { id: "embed", label: "Embed", status: "pending" },
  { id: "index", label: "Index", status: "retrying" },
  { id: "enrich", label: "Enrich", status: "skipped" },
  { id: "publish", label: "Publish", status: "failed" },
];

const jsonFixture = {
  name: "fixture",
  markup: "<img src=x onerror=alert(1)>",
  empty: {},
  list: [],
  missing: null,
  nested: { inner: { deep: "deep-value" } },
};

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
  const [selected, setSelected] = useState({ id: "parse", clicks: 0 });
  const [confirmed, setConfirmed] = useState(0);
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
        <div data-testid="status-badges" className="flex flex-wrap gap-2">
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
      <Section title="Stage timeline">
        <StageTimeline
          stages={stages}
          selectedId={selected.id}
          onSelect={(id) => setSelected((prev) => ({ id, clicks: prev.clicks + 1 }))}
        />
        <p className="text-meta text-fg-muted">
          Selected: <span data-testid="timeline-selected">{`${selected.id}:${selected.clicks}`}</span>
        </p>
      </Section>
      <Section title="Split pane">
        <div data-testid="split-pane">
          <SplitPane
            tabLabels={["Source", "Preview"]}
            left={<p>Left pane content</p>}
            right={<p>Right pane content</p>}
          />
        </div>
      </Section>
      <Section title="JSON viewer">
        <div data-testid="json-viewer">
          <JsonViewer value={jsonFixture} />
        </div>
      </Section>
      <Section title="Confirm dialog">
        <div className="flex items-center gap-3">
          <ConfirmDialog
            trigger={<Button variant="outline">Delete fixture</Button>}
            title="Delete fixture?"
            description="This removes fixture data only."
            confirmLabel="Confirm delete"
            onConfirm={async () => {
              await new Promise((resolve) => setTimeout(resolve, 300));
              setConfirmed((count) => count + 1);
            }}
          />
          <ConfirmDialog
            trigger={<Button variant="outline">Delete failing fixture</Button>}
            title="Delete failing fixture?"
            description="This fixture always rejects."
            confirmLabel="Confirm delete"
            onConfirm={() => Promise.reject(new Error("Fixture delete failed"))}
          />
          <span className="text-meta text-fg-muted">
            Confirmed: <span data-testid="confirm-count">{confirmed}</span>
          </span>
        </div>
      </Section>
      <StatusAnnouncer message="Component gallery loaded" />
    </div>
  );
}
