import { Input } from "@/components/ui/input";
import type { BuilderForm } from "@/lib/experiments";
import type { Option } from "../use-options";
import { SELECT } from "./dataset-step";

/** Phase 3: run size, budget and the judge; the numbers start from the default profile's evaluation group. */
export function SettingsStep({ form, patch, judgePrompts, configs }: { form: BuilderForm; patch: (changes: Partial<BuilderForm>) => void; judgePrompts: Option[]; configs: Option[] }) {
  const field = "flex flex-col gap-1 text-meta text-fg-2";
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <label className={`${field} md:col-span-2`}>
        Name
        <Input className="max-md:h-10" value={form.name} onChange={(event) => patch({ name: event.target.value })} />
      </label>
      <label className={field}>
        Repetitions (1 to 5)
        <Input type="number" min={1} max={5} className="max-md:h-10" value={form.repetitions} onChange={(event) => patch({ repetitions: Number(event.target.value) })} />
      </label>
      <label className={field}>
        Parallel questions
        <Input type="number" min={1} className="max-md:h-10" value={form.caseConcurrency} onChange={(event) => patch({ caseConcurrency: Number(event.target.value) })} />
      </label>
      <label className={field}>
        Max LLM calls
        <Input type="number" min={1} className="max-md:h-10" value={form.maxLlmCalls} onChange={(event) => patch({ maxLlmCalls: Number(event.target.value) })} />
      </label>
      <label className={field}>
        Cost ceiling (USD, optional)
        <Input type="number" min={0} step="any" inputMode="decimal" className="max-md:h-10" value={form.costCeiling} onChange={(event) => patch({ costCeiling: event.target.value })} />
      </label>
      <label className={field}>
        Judge prompt
        <select className={SELECT} value={form.judgePromptId} onChange={(event) => patch({ judgePromptId: event.target.value })}>
          <option value="">Choose</option>
          {judgePrompts.map((option) => (
            <option key={option.id} value={option.id}>{option.label}</option>
          ))}
        </select>
      </label>
      <label className={field}>
        Judge config
        <select className={SELECT} value={form.judgeConfigId} onChange={(event) => patch({ judgeConfigId: event.target.value })}>
          <option value="">Choose</option>
          {configs.map((option) => (
            <option key={option.id} value={option.id}>{option.label}</option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2 text-meta text-fg-2 max-md:min-h-10 md:col-span-2">
        <input type="checkbox" checked={form.includeFollowups} onChange={(event) => patch({ includeFollowups: event.target.checked })} />
        Include follow-up questions
      </label>
    </div>
  );
}
