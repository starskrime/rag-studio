import type { ReactNode } from "react";
import { COLUMNS, formatMetric, shortHash, type MetricKind, type VariantResult } from "@/lib/evaluation-results";
import { cn } from "@/lib/utils";

/** Pill geometry of the SVG (rx5, #202b3a fill, #344153 border); the label is the differentiator, not the colour. */
export function Pill({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("inline-flex h-5 items-center rounded-[5px] border border-line bg-[#202b3a] px-1.5 text-meta font-normal text-[#dbe5ef]", className)}>{children}</span>;
}
export const KindPill = ({ kind }: { kind: MetricKind }) => <Pill>{kind}</Pill>;

type Props = { variants: VariantResult[]; sortKey: string; order: "asc" | "desc"; onSort: (key: string) => void };

export function Leaderboard({ variants, sortKey, order, onSort }: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-y-1 text-meta">
        <caption className="sr-only">Metrics per variant. Sort by activating a column header.</caption>
        <thead>
          <tr className="text-left text-fg-muted">
            <th scope="col" className="px-2 py-1 font-normal">Variant</th>
            <th scope="col" className="px-2 py-1 font-normal">n</th>
            {COLUMNS.map((c) => (
              <th key={c.key} scope="col" aria-sort={sortKey === c.key ? (order === "asc" ? "ascending" : "descending") : "none"} className="px-2 py-1 align-top font-normal">
                <button type="button" onClick={() => onSort(c.key)} className="flex flex-col items-start gap-1 rounded-sm text-left hover:text-fg focus-visible:outline-2 focus-visible:outline-brand">
                  <span>{c.label}{sortKey === c.key && <span aria-hidden="true">{order === "asc" ? " ▲" : " ▼"}</span>}</span>
                  {variants[0] && <KindPill kind={c.pick(variants[0]).kind} />}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {variants.map((v) => (
            <tr key={v.variant_id} className="bg-raised text-[#cbd5e1] [&>td]:px-2 [&>td]:py-1.5 [&>td:first-child]:rounded-l-[3px] [&>td:last-child]:rounded-r-[3px]">
              <th scope="row" className="min-w-40 rounded-l-[3px] px-2 py-1.5 text-left align-top font-normal">
                <span className="font-semibold text-code-key">{v.label}</span>
                {v.diagnostic && <Pill className="ml-1.5 text-warning">DIAGNOSTIC: raw-text baseline</Pill>}
                <span className="mt-1 flex flex-wrap gap-1">
                  {Object.entries(v.config_hashes).map(([name, hash]) => (
                    <span key={name} title={`${name}: ${hash}`} className="rounded-[5px] border border-line px-1 font-mono text-fg-muted">{name.slice(0, 3)} {shortHash(hash)}</span>
                  ))}
                </span>
              </th>
              <td className="align-top">
                {v.counts.succeeded}/{v.counts.planned}
                {v.counts.failed > 0 && <span className="block text-error">{v.counts.failed} failed</span>}
              </td>
              {COLUMNS.map((c) => {
                const m = c.pick(v);
                const { text, title } = formatMetric(m, c.fmt);
                return (
                  <td key={c.key} className="align-top whitespace-nowrap" title={title}>
                    <span className={cn(title && "text-fg-muted italic")}>{text}</span>
                    <span className="block text-fg-muted">{m.n}/{m.denominator}</span>
                    {m.min !== undefined && m.max !== undefined && <span className="block text-fg-muted">{formatMetric({ ...m, value: m.min }, c.fmt).text}–{formatMetric({ ...m, value: m.max }, c.fmt).text}</span>}
                    {m.low_n && <span className="block text-warning">low n</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
