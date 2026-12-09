"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  controlKind,
  getPath,
  messagesByPath,
  visibleFields,
  type Check,
  type ConfigSchema,
  type Effective,
  type Json,
  type ShownField,
} from "@/lib/config";
import { PromptVersionSelect } from "./prompt-version-select";

const SELECT = "h-10 w-full rounded-lg border border-input bg-card px-2.5 disabled:opacity-50 md:h-8";

/** Lists and objects are edited as JSON; invalid text stays local and is not applied. */
function JsonControl({ id, value, describedBy, disabled, onChange }: { id: string; value: Json; describedBy: string; disabled: boolean; onChange: (value: Json) => void }) {
  const [text, setText] = useState(JSON.stringify(value));
  const [invalid, setInvalid] = useState(false);
  return (
    <Textarea
      id={id}
      className="font-mono"
      value={text}
      disabled={disabled}
      aria-invalid={invalid}
      aria-describedby={describedBy}
      onChange={(event) => {
        setText(event.target.value);
        try {
          onChange(JSON.parse(event.target.value));
          setInvalid(false);
        } catch {
          setInvalid(true);
        }
      }}
    />
  );
}

function Control({ field, value, schema, id, describedBy, onChange }: { field: ShownField; value: Json; schema: ConfigSchema; id: string; describedBy: string; onChange: (value: Json) => void }) {
  const disabled = field.disabledReason !== null;
  const kind = controlKind(field);
  if (kind === "prompt") {
    return <PromptVersionSelect id={id} purpose={field.prompt_purpose as string} value={value as string} disabled={disabled} describedBy={describedBy} onChange={onChange} />;
  }
  if (kind === "model" || kind === "enum") {
    const options = kind === "model" ? schema.model_catalog.filter((model) => model.kind === field.model_kind).map((model) => model.id) : (field.enum as string[]);
    return (
      <select id={id} aria-describedby={describedBy} value={value as string} disabled={disabled} className={SELECT} onChange={(event) => onChange(event.target.value)}>
        {!options.includes(value as string) && <option value={value as string}>{String(value)}</option>}
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    );
  }
  if (kind === "boolean") {
    return <input id={id} type="checkbox" className="size-5" aria-describedby={describedBy} checked={value === true} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />;
  }
  if (kind === "list" || kind === "json") {
    return <JsonControl id={id} value={value} describedBy={describedBy} disabled={disabled} onChange={onChange} />;
  }
  // An emptied input means null: the server rejects it where the setting is required.
  return (
    <Input
      id={id}
      className="max-md:h-10"
      type={kind === "number" ? "number" : "text"}
      step={kind === "number" ? "any" : undefined}
      min={field.minimum ?? undefined}
      max={field.maximum ?? undefined}
      value={value === null || value === undefined ? "" : String(value)}
      placeholder={value === null ? "none" : undefined}
      disabled={disabled}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value === "" ? null : kind === "number" ? Number(event.target.value) : event.target.value)}
    />
  );
}

/** One setting: label with unit, its control, the description with range, then errors and warnings; a disabled one explains why on focus. */
export function FieldRow({ field, draft, schema, errors, warnings, serverReason, onChange }: { field: ShownField; draft: Effective; schema: ConfigSchema; errors?: string[]; warnings?: string[]; serverReason?: string; onChange: (path: string, value: Json) => void }) {
  const id = `cfg-${field.path}`;
  const hint = `${id}-hint`;
  // A local (llama.cpp) model or a connected server has a fixed output size and no API cost.
  const local = field.path.startsWith("embedding.") ? schema.model_catalog.find((m) => m.id === getPath(draft, "embedding.model") && (m.runtime === "tei" || m.runtime === "openai-compatible")) : undefined;
  const reason = field.disabledReason ?? serverReason ?? (local && field.path === "embedding.dimensions" ? `Fixed at ${local.dimensions} by the ${local.runtime === "llama.cpp" ? "local model" : "connected server"}.` : null);
  const shown = { ...field, disabledReason: reason };
  const range = [field.minimum !== null && `min ${field.minimum}`, field.maximum !== null && `max ${field.maximum}`].filter(Boolean).join(", ");
  const row = (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id} className="flex flex-wrap items-center gap-2">
        {field.title ?? field.name}
        {field.unit && <span className="text-meta font-normal text-fg-muted">({field.unit})</span>}
        {field.requires_new_index_variant && <Badge variant="outline">New index variant</Badge>}
        {local && field.path === "embedding.model" && <Badge variant="outline">{local.runtime === "llama.cpp" ? "local" : "connection"}</Badge>}
      </Label>
      <Control field={shown} value={getPath(draft, field.path)} schema={schema} id={id} describedBy={hint} onChange={(value) => onChange(field.path, value)} />
      <div id={hint} className="flex flex-col text-meta">
        <span className="text-fg-muted">
          {field.description}
          {range && ` (${range})`}
        </span>
        {local && field.path === "embedding.model" && <span className="text-fg-2">{local.dimensions} dimensions (fixed) · {local.runtime === "llama.cpp" ? "local" : "your server"}, no API cost</span>}
        {errors?.map((message) => (
          <span key={message} role="alert" className="text-error">
            {message}
          </span>
        ))}
        {warnings?.map((message) => (
          <span key={message} className="text-fg-2">
            {message}
          </span>
        ))}
      </div>
    </div>
  );
  return reason ? (
    <Tooltip>
      <TooltipTrigger asChild>
        <div role="group" tabIndex={0} aria-label={`${field.title ?? field.name}: disabled. ${reason}`} className="rounded-lg focus-visible:outline-2 focus-visible:outline-ring">
          {row}
        </div>
      </TooltipTrigger>
      <TooltipContent>{reason}</TooltipContent>
    </Tooltip>
  ) : (
    <div>{row}</div>
  );
}

/** Every spec 16 group in the server's order, with the effective value, unit, range and description of each setting. */
export function ConfigForm({
  schema,
  draft,
  check,
  onChange,
}: {
  schema: ConfigSchema;
  draft: Effective;
  check: Check | undefined;
  onChange: (path: string, value: Json) => void;
}) {
  const known = new Set(schema.ui_fields.map((field) => field.path));
  const errors = messagesByPath(check?.errors ?? [], known);
  const warnings = messagesByPath(check?.warnings ?? [], known);
  const disabledByServer = new Map((check?.disabled_fields ?? []).map((item) => [item.path, item.reason]));

  const groups = [...schema.groups]
    .sort((a, b) => a.order - b.order)
    .map((group) => {
      const fields = visibleFields(schema.ui_fields, draft, group.key);
      const issues = fields.reduce((sum, { path }) => sum + (errors[path]?.length ?? 0) + (warnings[path]?.length ?? 0), 0);
      return { group, fields, issues };
    });
  const [tab, setTab] = useState(groups[0].group.key);

  return (
    <div className="flex flex-col gap-6">
      {errors[""] && (
        <ul role="alert" className="list-disc pl-5 text-meta text-error">
          {errors[""].map((message) => (
            <li key={message}>{message}</li>
          ))}
        </ul>
      )}
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="max-w-full justify-start overflow-x-auto">
          {groups.map(({ group, issues }) => (
            <TabsTrigger key={group.key} value={group.key}>
              {group.title}
              {issues > 0 && (
                <Badge variant="outline" className="border-error text-error" aria-label={`${issues} to fix`}>
                  {issues}
                </Badge>
              )}
            </TabsTrigger>
          ))}
        </TabsList>
        {groups.map(({ group, fields }) => (
          // forceMount keeps every tab's controls alive, so unapplied JSON text survives a tab switch.
          <TabsContent key={group.key} value={group.key} forceMount aria-label={group.title} className="rounded-md border border-line bg-panel p-4 data-[state=inactive]:hidden">
            <div role="group" aria-label={group.title} className="flex min-w-0 flex-col gap-4">
              {fields.map((field) => (
                <FieldRow key={field.path} field={field} draft={draft} schema={schema} errors={errors[field.path]} warnings={warnings[field.path]} serverReason={disabledByServer.get(field.path)} onChange={onChange} />
              ))}
            </div>
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
