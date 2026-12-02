import { SELECT } from "@/app/evaluations/field";
import { Input } from "@/components/ui/input";
import type { Filters } from "@/lib/evaluation-results";

const MODALITIES = ["text", "diagram", "formula", "table", "cross_section", "mixed", "none"];

type Props = { filters: Filters; variants: { id: string; label: string }[]; onChange: (key: keyof Filters, value: string) => void };

export function ResultsFilters({ filters, variants, onChange }: Props) {
  const select = (key: keyof Filters, label: string, options: [string, string][]) => (
    <label className="flex flex-col gap-1 text-meta text-fg-muted">
      {label}
      <select className={SELECT} value={filters[key] ?? ""} onChange={(e) => onChange(key, e.target.value)}>
        <option value="">All</option>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
  );
  // Text filters apply on Enter or blur, so typing does not refetch on every key.
  const text = (key: keyof Filters, label: string) => (
    <label className="flex flex-col gap-1 text-meta text-fg-muted">
      {label}
      <Input
        key={filters[key] ?? ""}
        defaultValue={filters[key] ?? ""}
        className="h-10 md:h-8"
        onBlur={(e) => e.target.value !== (filters[key] ?? "") && onChange(key, e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && onChange(key, e.currentTarget.value)}
      />
    </label>
  );
  return (
    <form role="search" aria-label="Result filters" className="grid grid-cols-2 gap-3 md:grid-cols-5" onSubmit={(e) => e.preventDefault()}>
      {select("modality", "Modality", MODALITIES.map((m) => [m, m]))}
      {text("category", "Category")}
      {select("answerable", "Answerable", [["true", "Answerable"], ["false", "Unanswerable"]])}
      {text("question_id", "Question")}
      {select("variant_id", "Variant", variants.map((v) => [v.id, v.label]))}
    </form>
  );
}
