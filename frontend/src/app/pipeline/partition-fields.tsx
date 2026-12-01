"use client";

import { useId } from "react";
import { messagesByPath, setPath, visibleFields, type ConfigSchema, type Effective, type Json } from "@/lib/config";
import type { Overrides } from "@/lib/runs";
import { FieldRow } from "../configuration/config-form";

/** The partition settings of the run, editable on top of the chosen config version. */
export function PartitionFields({ schema, draft, errors, onChange }: { schema: ConfigSchema; draft: Effective; errors: { path: string; message: string }[]; onChange: (overrides: Overrides) => void }) {
  const messages = messagesByPath(errors, new Set(schema.ui_fields.map((field) => field.path)));
  const heading = useId();
  return (
    <div role="group" aria-labelledby={heading} className="flex min-w-0 flex-col gap-4">
      <h3 id={heading} className="font-semibold">
        Partitioning
      </h3>
      {visibleFields(schema.ui_fields, draft, "partition").map((field) => (
        <FieldRow key={field.path} field={field} draft={draft} schema={schema} errors={messages[field.path]} onChange={(path: string, value: Json) => onChange({ partition: setPath(draft, path, value).partition as Effective })} />
      ))}
    </div>
  );
}
