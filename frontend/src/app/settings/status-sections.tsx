"use client";

import { useQuery } from "@tanstack/react-query";
import { ErrorState } from "@/components/error-state";
import { MetricCard } from "@/components/metric-card";
import { StatusBadge } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import { formatBytes } from "@/lib/documents";
import { getSettingsStatus, type SettingsStatus } from "@/lib/settings";

const LIMIT_LABELS: Record<keyof SettingsStatus["limits"], string> = {
  max_upload_mb: "Max upload (MB)",
  max_pdf_pages: "Max PDF pages",
  max_concurrency: "Max concurrency",
  max_render_dpi: "Max render DPI",
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export function StatusSections() {
  const { data, error, isPending, refetch } = useQuery<SettingsStatus, ApiError>({
    queryKey: ["settings-status"],
    queryFn: getSettingsStatus,
  });

  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (isPending)
    return (
      <div aria-busy="true" className="flex flex-col gap-2">
        {[0, 1, 2].map((row) => (
          <Skeleton key={row} className="h-11" />
        ))}
      </div>
    );

  const configured = data.credentials.openai_api_key.configured;
  return (
    <>
      <Section title="Credentials">
        <div className="flex items-center gap-3 rounded-lg border border-line bg-card px-3 py-2.5">
          <StatusBadge status={configured ? "completed" : "failed"} label={configured ? "Configured" : "Not configured"} />
          <span className="font-semibold">OpenAI API key</span>
        </div>
      </Section>

      <Section title="Model availability">
        <p className="text-meta text-fg-muted">
          Listed in catalog, not probed: availability is {configured ? "assumed from the configured key" : "unknown without a key"}.
        </p>
        <ul aria-label="Models" className="flex flex-col gap-2">
          {data.models.map((m) => (
            <li key={m.id} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line bg-card px-3 py-2.5">
              <span className="min-w-0 break-all font-semibold">{m.id}</span>
              <span className="text-meta text-fg-muted">{m.kind}</span>
              <span className="text-meta text-fg-2">
                {m.available === null ? "Unknown" : m.available ? "Available" : "Unavailable"}
              </span>
              {!m.verified && <span className="text-meta text-fg-muted">unverified entry</span>}
              <span className="text-meta text-fg-2 md:ml-auto">{m.capabilities.join(", ") || "no flags"}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Limits">
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
          {Object.entries(data.limits).map(([key, value]) => (
            <MetricCard key={key} label={LIMIT_LABELS[key as keyof SettingsStatus["limits"]]} value={value} />
          ))}
        </div>
      </Section>

      <Section title="Storage">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <MetricCard label="Database" value={formatBytes(data.storage.db_bytes)} />
          <MetricCard label="Artifacts" value={formatBytes(data.storage.artifacts_bytes)} />
          <MetricCard label="Free disk" value={formatBytes(data.storage.free_bytes)} />
        </div>
      </Section>
    </>
  );
}
