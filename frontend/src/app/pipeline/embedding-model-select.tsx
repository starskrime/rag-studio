"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import type { CatalogModel } from "@/lib/config";
import { getRuntime, testConnection } from "@/lib/embeddings";
import { getSettingsStatus } from "@/lib/settings";

const GROUPS = [
  { runtime: "openai", label: "OpenAI" },
  { runtime: "openai-compatible", label: "Connected servers" },
  { runtime: "llama.cpp", label: "In-app models" },
];
const CONN = "conn:";

type Props = { id: string; className: string; models: CatalogModel[]; value: string; disabled: boolean; onChange: (model: string) => void };

/** Embedding models grouped by where they run. The step probes each runtime once when it opens; a model that cannot embed now is disabled with the reason. */
export function EmbeddingModelSelect({ id, className, models, value, disabled, onChange }: Props) {
  const settings = useQuery({ queryKey: ["settings-status"], queryFn: getSettingsStatus });
  const runtime = useQuery({ queryKey: ["embeddings-runtime"], queryFn: getRuntime });
  const connected = models.filter((model) => model.runtime === "openai-compatible");
  const tests = useQueries({ queries: connected.map((model) => ({ queryKey: ["embedding-connection-test", model.id], queryFn: () => testConnection(model.id.slice(CONN.length)), retry: false })) });
  const reason = (model: CatalogModel) => {
    if (model.runtime === "llama.cpp" && runtime.data?.needs_gguf.includes(model.id)) return "needs GGUF re-download";
    if (model.runtime === "llama.cpp") return runtime.isError || (runtime.data && (!runtime.data.reachable || !runtime.data.catalog_ids.includes(model.id))) ? "not served" : null;
    if (model.runtime === "openai-compatible") return tests[connected.indexOf(model)]?.isError ? "connection failing" : null;
    return settings.data && !settings.data.credentials.openai_api_key.configured ? "no API key" : null;
  };
  const unavailable = models.filter(reason).map((model) => `${model.id} (${reason(model)})`);
  return (
    <>
      <select id={id} className={className} value={value} disabled={disabled} aria-describedby={unavailable.length ? `${id}-hint` : undefined} onChange={(event) => onChange(event.target.value)}>
        {GROUPS.map((group) => {
          const inGroup = models.filter((model) => (model.runtime ?? "openai") === group.runtime);
          return inGroup.length > 0 && (
            <optgroup key={group.runtime} label={group.label}>
              {inGroup.map((model) => (
                <option key={model.id} value={model.id} disabled={!!reason(model)}>
                  {model.id}
                  {reason(model) ? ` (${reason(model)})` : ""}
                </option>
              ))}
            </optgroup>
          );
        })}
      </select>
      {unavailable.length > 0 && (
        <p id={`${id}-hint`} className="text-meta text-fg-2">
          Unavailable now: {unavailable.join(", ")}.
        </p>
      )}
    </>
  );
}
