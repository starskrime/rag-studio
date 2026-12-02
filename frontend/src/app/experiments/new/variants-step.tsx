import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { FIELD_LABELS, VARIANT_FIELDS, type BuilderForm, type VariantField, type VariantInput } from "@/lib/experiments";
import { Choice } from "../choice";
import type { Option } from "../use-options";
import { SELECT } from "./dataset-step";

export type Pickers = { indexes: Option[]; rewrite: Option[]; answer: Option[]; configs: Option[] };
const NO_REWRITE: Option = { id: "", label: "No query rewrite" };
export const EMPTY_VARIANT: VariantInput = { label: "", index_variant_id: "", retrieval_config_version_id: "", query_rewrite_prompt_version_id: "", answer_prompt_version_id: "", generation_config_version_id: "" };

export function optionsFor(field: VariantField, pickers: Pickers): Option[] {
  if (field === "index_variant_id") return pickers.indexes;
  if (field === "query_rewrite_prompt_version_id") return [NO_REWRITE, ...pickers.rewrite];
  if (field === "answer_prompt_version_id") return pickers.answer;
  return pickers.configs;
}

function VariantForm({ value, pickers, onChange, withLabel = false }: { value: VariantInput; pickers: Pickers; onChange: (value: VariantInput) => void; withLabel?: boolean }) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {withLabel && (
        <label className="flex flex-col gap-1 text-meta text-fg-2">
          Label (optional)
          <Input className="max-md:h-10" value={value.label ?? ""} onChange={(event) => onChange({ ...value, label: event.target.value })} />
        </label>
      )}
      {VARIANT_FIELDS.map((field) => (
        <label key={field} className="flex min-w-0 flex-col gap-1 text-meta text-fg-2">
          {FIELD_LABELS[field]}
          <select className={SELECT} value={value[field] ?? ""} onChange={(event) => onChange({ ...value, [field]: event.target.value })}>
            {field !== "query_rewrite_prompt_version_id" && <option value="">Choose</option>}
            {optionsFor(field, pickers).map((option) => (
              <option key={option.id} value={option.id}>{option.label}</option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}

const MODES = [
  { value: "explicit", label: "Explicit variants" },
  { value: "one_factor", label: "One factor" },
  { value: "cartesian", label: "Cartesian" },
] as const;

/** Phase 2: how the variants are defined; the expanded list comes back from the backend plan (phase 4), never expanded here. */
export function VariantsStep({ form, patch, pickers }: { form: BuilderForm; patch: (changes: Partial<BuilderForm>) => void; pickers: Pickers }) {
  const toggle = (field: VariantField, id: string) => {
    const picked = form.factors[field] ?? [];
    patch({ factors: { ...form.factors, [field]: picked.includes(id) ? picked.filter((value) => value !== id) : [...picked, id] } });
  };
  const varied = form.mode === "one_factor" ? [form.oneFactor] : VARIANT_FIELDS;
  return (
    <div className="flex flex-col gap-4">
      <div role="radiogroup" aria-label="Variant mode" className="flex flex-wrap gap-2">
        {MODES.map((mode) => (
          <Button key={mode.value} type="button" role="radio" aria-checked={form.mode === mode.value} variant={form.mode === mode.value ? "default" : "outline"} size="sm" className="max-md:h-10" onClick={() => patch({ mode: mode.value })}>
            {mode.label}
          </Button>
        ))}
      </div>
      {form.mode === "explicit" ? (
        <>
          {form.variants.map((variant, index) => (
            <fieldset key={index} className="flex flex-col gap-3 rounded-md border border-line p-3">
              <legend className="px-1 text-meta font-bold text-fg">Variant {index + 1}</legend>
              <VariantForm withLabel value={variant} pickers={pickers} onChange={(next) => patch({ variants: form.variants.map((v, i) => (i === index ? next : v)) })} />
              {form.variants.length > 1 && (
                <div>
                  <Button type="button" variant="outline" size="sm" className="max-md:h-10" onClick={() => patch({ variants: form.variants.filter((_, i) => i !== index) })}>Remove variant {index + 1}</Button>
                </div>
              )}
            </fieldset>
          ))}
          <div>
            <Button type="button" variant="outline" size="sm" className="max-md:h-10" onClick={() => patch({ variants: [...form.variants, EMPTY_VARIANT] })}>Add variant</Button>
          </div>
        </>
      ) : (
        <>
          <fieldset className="flex flex-col gap-3 rounded-md border border-line p-3">
            <legend className="px-1 text-meta font-bold text-fg">Base variant</legend>
            <VariantForm value={form.base} pickers={pickers} onChange={(base) => patch({ base })} />
          </fieldset>
          {form.mode === "one_factor" && (
            <label className="flex flex-col gap-1 text-meta text-fg-2 md:max-w-sm">
              Factor to vary
              <select className={SELECT} value={form.oneFactor} onChange={(event) => patch({ oneFactor: event.target.value as VariantField })}>
                {VARIANT_FIELDS.map((field) => (
                  <option key={field} value={field}>{FIELD_LABELS[field]}</option>
                ))}
              </select>
            </label>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            {varied.map((field) => (
              <Choice key={field} legend={`Values for ${FIELD_LABELS[field]}`} options={optionsFor(field, pickers)} picked={form.factors[field] ?? []} onToggle={(id) => toggle(field, id)} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
