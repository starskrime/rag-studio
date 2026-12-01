"use client";

import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DIFFICULTIES, MODALITIES, type EvalCase, type ManifestEntry } from "@/lib/evaluation-datasets";
import { Field, SELECT } from "../field";
import { AnchorEditor } from "./anchor-editor";

/** Every field of one case. A read-only version disables the whole fieldset; only a case added in this draft can change its id. */
export function CaseEditor({
  value,
  otherIds,
  manifest,
  kbId,
  readOnly,
  idEditable,
  onChange,
  onAddDocument,
  onRemove,
}: {
  value: EvalCase;
  otherIds: string[];
  manifest: ManifestEntry[];
  kbId: string | null;
  readOnly: boolean;
  idEditable: boolean;
  onChange: (next: EvalCase) => void;
  onAddDocument: (entry: ManifestEntry) => void;
  onRemove: () => void;
}) {
  const set = (change: Partial<EvalCase>) => onChange({ ...value, ...change });
  return (
    <fieldset disabled={readOnly} aria-label={`Case ${value.case_id}`} className="flex min-w-0 flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="min-w-0 truncate text-meta font-bold text-fg" title={value.case_id}>
          Case {value.case_id}
        </h2>
        {!readOnly && (
          <Button type="button" variant="outline" size="sm" className="max-md:h-10" onClick={onRemove}>
            <Trash2 aria-hidden="true" />
            Remove case
          </Button>
        )}
      </div>
      <Field label="Case id">
        <Input className="max-md:h-10" value={value.case_id} disabled={readOnly || !idEditable} onChange={(event) => set({ case_id: event.target.value })} />
      </Field>
      <Field label="Question">
        <Textarea value={value.question} onChange={(event) => set({ question: event.target.value })} />
      </Field>
      <Field label="Expected answer">
        <Textarea value={value.expected_answer} onChange={(event) => set({ expected_answer: event.target.value })} />
      </Field>
      <Field label="Answer criteria (one per line)">
        <Textarea
          value={value.answer_criteria.join("\n")}
          onChange={(event) => set({ answer_criteria: event.target.value.split("\n") })}
          onBlur={() => set({ answer_criteria: value.answer_criteria.filter((line) => line.trim()) })}
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Modality">
          <select className={SELECT} value={value.modality} onChange={(event) => set({ modality: event.target.value as EvalCase["modality"] })}>
            {MODALITIES.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </Field>
        <Field label="Difficulty">
          <select className={SELECT} value={value.difficulty} onChange={(event) => set({ difficulty: event.target.value as EvalCase["difficulty"] })}>
            {DIFFICULTIES.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </Field>
        <Field label="Category">
          <Input className="max-md:h-10" value={value.category} onChange={(event) => set({ category: event.target.value })} />
        </Field>
        <Field label="Parent case">
          <select className={SELECT} value={value.parent_case_id ?? ""} onChange={(event) => set({ parent_case_id: event.target.value || null })}>
            <option value="">None</option>
            {otherIds.map((id) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </Field>
      </div>
      <label className="flex items-center gap-2 text-meta text-fg-2 max-md:min-h-10">
        <input type="checkbox" checked={value.answerable} onChange={(event) => set({ answerable: event.target.checked })} />
        Answerable from the documents
      </label>
      <AnchorEditor anchors={value.evidence_anchors} manifest={manifest} kbId={kbId} onChange={(evidence_anchors) => set({ evidence_anchors })} onAddDocument={onAddDocument} />
    </fieldset>
  );
}
