"use client";

import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Scatter, ScatterChart, XAxis, YAxis, ZAxis } from "recharts";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ChartContainer, ChartTooltip } from "@/components/ui/chart";
import type { ApiError } from "@/lib/api";
import { getProjection, type Projection, type ProjectionPoint } from "@/lib/vectors";

const LIMITS = [500, 1000, 2000];
const SELECT = "h-10 rounded-lg border border-input bg-card px-2.5 md:h-8";
const TICK = { fill: "var(--color-fg-muted)", fontSize: 12 };
const pct = (ratio: number) => `${(ratio * 100).toFixed(1)}%`;

/** One point: selected beats search hit beats plain, each with its own shape or ring so colour is never the only cue. */
function Dot({ cx = 0, cy = 0, payload, selected, hits, onSelect }: { cx?: number; cy?: number; payload?: ProjectionPoint; selected: string | null; hits: Set<string>; onSelect: (id: string) => void }) {
  if (!payload) return null;
  const pick = () => onSelect(payload.id);
  if (payload.id === selected) return <circle cx={cx} cy={cy} r={7} fill="var(--color-brand)" stroke="var(--color-fg)" strokeWidth={2} onClick={pick} className="cursor-pointer" />;
  if (hits.has(payload.id)) return <path d={`M${cx} ${cy - 7}L${cx + 7} ${cy}L${cx} ${cy + 7}L${cx - 7} ${cy}Z`} fill="var(--color-warning)" onClick={pick} className="cursor-pointer" />;
  return <circle cx={cx} cy={cy} r={4} fill="var(--color-code-key)" onClick={pick} className="cursor-pointer" />;
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-meta text-fg-2">
      <li className="flex items-center gap-1.5"><svg aria-hidden width="12" height="12"><circle cx="6" cy="6" r="4" fill="var(--color-code-key)" /></svg>Record</li>
      <li className="flex items-center gap-1.5"><svg aria-hidden width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--color-brand)" stroke="var(--color-fg)" strokeWidth="2" /></svg>Selected record</li>
      <li className="flex items-center gap-1.5"><svg aria-hidden width="14" height="14"><path d="M7 1L13 7L7 13L1 7Z" fill="var(--color-warning)" /></svg>Search hit</li>
    </ul>
  );
}

/** The 2D PCA view of a variant's vectors. The server's label is shown verbatim: these coordinates are not retrieval distances. */
export function VectorScatter({ kb, variantId, limit, onLimit, selected, hits, onSelect }: { kb: string; variantId: string; limit: number; onLimit: (limit: number) => void; selected: string | null; hits: Set<string>; onSelect: (id: string) => void }) {
  const projection = useQuery<Projection, ApiError>({ queryKey: ["vector-projection", kb, variantId, limit], queryFn: () => getProjection(kb, variantId, limit), placeholderData: (previous) => previous });
  const { data, error } = projection;
  if (error?.code === "insufficient_points") return <EmptyState title="A projection needs at least 3 records" description="Index more documents, then come back to the scatter view." />;
  if (error) return <ErrorState error={error} onRetry={() => void projection.refetch()} />;
  if (!data) return <Skeleton aria-busy="true" className="h-80" />;
  const [pc1, pc2] = data.explained_variance_ratio;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <p className="font-semibold text-warning">{data.label}</p>
      <p className="text-meta text-fg-muted">
        {data.n_points} points{data.truncated ? ` (the first ${data.n_points} records; the collection holds more)` : ""}. PC1 {pct(pc1)}, PC2 {pct(pc2)} of the variance of the projected data.
      </p>
      {data.note && <p role="status" className="text-meta text-fg-2">{data.note}</p>}
      <label className="flex w-fit flex-col gap-1 text-meta text-fg-muted">
        Points shown
        <select className={SELECT} value={limit} onChange={(e) => onLimit(Number(e.target.value))}>
          {LIMITS.map((l) => <option key={l} value={l}>{l}</option>)}
        </select>
      </label>
      <div role="img" aria-label={`Scatter plot of ${data.n_points} records projected to two dimensions`} className="rounded-md border border-line bg-panel p-3">
        <ChartContainer config={{}} className="aspect-auto h-80 w-full rounded-sm bg-canvas [&_g:focus:not(:focus-visible)]:outline-none">
          <ScatterChart accessibilityLayer margin={{ top: 12, right: 16, bottom: 12, left: 4 }}>
            <CartesianGrid stroke="var(--color-line)" strokeOpacity={0.5} />
            <XAxis type="number" dataKey="x" name="PC1" tick={TICK} tickFormatter={(v: number) => v.toFixed(2)} label={{ value: "PC1", position: "insideBottom", offset: -4, fill: "var(--color-fg-muted)" }} height={40} />
            <YAxis type="number" dataKey="y" name="PC2" tick={TICK} tickFormatter={(v: number) => v.toFixed(2)} label={{ value: "PC2", angle: -90, position: "insideLeft", fill: "var(--color-fg-muted)" }} width={52} />
            <ZAxis range={[40, 40]} />
            <ChartTooltip
              cursor={false}
              content={({ payload }) => {
                const p = payload?.[0]?.payload as ProjectionPoint | undefined;
                return p ? (
                  <div className="rounded-md border border-line bg-raised px-2 py-1 text-meta">
                    <p className="font-mono">{p.id}</p>
                    <p>{p.modality}</p>
                    <p className="text-fg-muted">Coordinates are illustrative</p>
                  </div>
                ) : null;
              }}
            />
            <Scatter data={data.points} isAnimationActive={false} shape={(props: { cx?: number; cy?: number; payload?: ProjectionPoint }) => <Dot {...props} selected={selected} hits={hits} onSelect={onSelect} />} />
          </ScatterChart>
        </ChartContainer>
      </div>
      <Legend />
      <details className="rounded-lg border border-line bg-panel px-3 py-2">
        <summary className="cursor-pointer">Show as table</summary>
        <div className="max-h-64 overflow-auto pt-2">
          <table className="w-full min-w-[28rem] text-meta">
            <thead>
              <tr className="text-left text-fg-muted"><th scope="col">Vector id</th><th scope="col">PC1</th><th scope="col">PC2</th><th scope="col">Modality</th></tr>
            </thead>
            <tbody>
              {data.points.map((p) => (
                <tr key={p.id}>
                  <td className="max-w-40 truncate font-mono"><button type="button" aria-pressed={p.id === selected} className="underline focus-visible:ring-2 focus-visible:ring-ring" onClick={() => onSelect(p.id)}>{p.id}</button></td>
                  <td className="font-mono">{p.x.toFixed(3)}</td>
                  <td className="font-mono">{p.y.toFixed(3)}</td>
                  <td>{p.modality}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
