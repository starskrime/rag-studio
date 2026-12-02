import type { Option } from "./use-options";

/** A checkbox group of options; the picked ids are the caller's state. */
export function Choice({ legend, options, picked, onToggle }: { legend: string; options: Option[]; picked: string[]; onToggle: (id: string) => void }) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-1 rounded-md border border-line p-3">
      <legend className="px-1 text-meta font-bold text-fg">{legend}</legend>
      {options.length === 0 && <p className="text-meta text-fg-muted">Nothing to choose yet.</p>}
      {options.map((option) => (
        <label key={option.id} className="flex items-center gap-2 text-meta text-fg-2 max-md:min-h-10">
          <input type="checkbox" checked={picked.includes(option.id)} onChange={() => onToggle(option.id)} />
          <span className="truncate" title={option.label}>{option.label}</span>
        </label>
      ))}
    </fieldset>
  );
}
