"use client";

import { messagesByPath, setPath, visibleFields, withStrategy, type ConfigSchema, type Effective, type Json } from "@/lib/config";
import type { Overrides } from "@/lib/runs";
import { FieldRow } from "../configuration/config-form";

const GROUPS = ["chunking", "visual_association"] as const;

/** The chunking and visual-association settings of the run, editable on top of the chosen config version; only the selected strategy's fields show. */
export function ChunkingFields({ schema, draft, errors, onChange }: { schema: ConfigSchema; draft: Effective; errors: { path: string; message: string }[]; onChange: (overrides: Overrides) => void }) {
  const messages = messagesByPath(errors, new Set(schema.ui_fields.map((field) => field.path)));
  const change = (path: string, value: Json) => {
    const next = path === "chunking.strategy" ? withStrategy(schema, draft, value as string) : setPath(draft, path, value);
    onChange({ chunking: next.chunking as Effective, visual_association: next.visual_association as Effective });
  };
  return (
    <fieldset className="flex min-w-0 flex-col gap-4 rounded-lg border border-line p-3">
      <legend className="px-1 font-semibold">Chunking</legend>
      {GROUPS.flatMap((group) => visibleFields(schema.ui_fields, draft, group)).map((field) => (
        <FieldRow key={field.path} field={field} draft={draft} schema={schema} errors={messages[field.path]} onChange={change} />
      ))}
      {messages[""]?.map((message) => (
        <p key={message} role="alert" className="text-meta text-error">
          {message}
        </p>
      ))}
    </fieldset>
  );
}
