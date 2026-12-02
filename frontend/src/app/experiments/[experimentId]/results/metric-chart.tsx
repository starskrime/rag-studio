import { useState } from "react";
import { Bar, BarChart, LabelList, XAxis, YAxis } from "recharts";
import { SELECT } from "@/app/evaluations/field";
import { ChartContainer } from "@/components/ui/chart";
import { chartAlt, COLUMNS, formatMetric, type VariantResult } from "@/lib/evaluation-results";
import { KindPill } from "./leaderboard";

const TICK = { fill: "var(--color-fg-muted)", fontSize: 12 };

export function MetricChart({ variants, initialKey }: { variants: VariantResult[]; initialKey: string }) {
  const [key, setKey] = useState(initialKey);
  const [table, setTable] = useState(false);
  const col = COLUMNS.find((c) => c.key === key) ?? COLUMNS[0];
  const bars = variants.flatMap((v) => {
    const value = col.pick(v).value;
    return value === null ? [] : [{ label: v.label, value, text: formatMetric(col.pick(v), col.fmt).text }];
  });
  return (
    <section aria-labelledby="chart-title" className="flex min-w-0 flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="chart-title" className="text-body font-bold text-[#e2e8f0]">Metric by variant</h2>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-meta text-fg-muted">
            Metric
            <select className={SELECT} value={key} onChange={(e) => setKey(e.target.value)}>
              {COLUMNS.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
          </label>
          {variants[0] && <KindPill kind={col.pick(variants[0]).kind} />}
          <button type="button" aria-pressed={table} onClick={() => setTable(!table)} className="h-10 rounded-lg border border-input px-3 hover:bg-raised md:h-8">
            {table ? "Hide data table" : "Show data table"}
          </button>
        </div>
      </div>
      {bars.length > 0 ? (
        <div role="img" aria-label={chartAlt(variants, key)}>
          <ChartContainer config={{}} className="aspect-auto w-full" style={{ height: 48 + bars.length * 40 }}>
            <BarChart accessibilityLayer layout="vertical" data={bars} margin={{ top: 4, right: 72, bottom: 4, left: 4 }}>
              <XAxis type="number" hide domain={[0, "dataMax"]} />
              <YAxis type="category" dataKey="label" width={96} tick={TICK} tickLine={false} />
              <Bar dataKey="value" fill="var(--color-brand)" isAnimationActive={false} radius={3}>
                <LabelList dataKey="text" position="right" fill="var(--color-fg)" fontSize={12} />
              </Bar>
            </BarChart>
          </ChartContainer>
        </div>
      ) : (
        <p role="img" aria-label={chartAlt(variants, key)} className="text-fg-2">No variant has a value for this metric; see the data table for the reasons.</p>
      )}
      {table && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-meta">
            <caption className="sr-only">{col.label} by variant</caption>
            <thead className="text-fg-muted"><tr><th scope="col" className="px-2 py-1 font-normal">Variant</th><th scope="col" className="px-2 py-1 font-normal">{col.label}</th></tr></thead>
            <tbody>
              {variants.map((v) => {
                const { text, title } = formatMetric(col.pick(v), col.fmt);
                return (
                  <tr key={v.variant_id} className="border-t border-line">
                    <th scope="row" className="px-2 py-1 font-normal text-code-key">{v.label}</th>
                    <td className="px-2 py-1" title={title}>{title ? `unavailable (${title})` : text}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
