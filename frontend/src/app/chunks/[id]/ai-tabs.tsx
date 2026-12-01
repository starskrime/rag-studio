import { CircleCheck } from "lucide-react";
import { JsonViewer } from "@/components/json-viewer";
import type { ChunkDetail } from "@/lib/explorer";

/** Shown on both AI tabs for a chunk that never needed a model call: a success, not an error. */
function SkippedPanel({ reason }: { reason: string | null }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-success-line bg-success-bg p-4 text-success">
      <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div>
        <p className="font-semibold">Skipped: no AI call</p>
        <p className="text-fg-2">{reason === "text_only" || !reason ? "Text-only chunks use the original text for search, so nothing was summarized." : reason}</p>
      </div>
    </div>
  );
}

const Block = ({ title, text }: { title: string; text: string }) => (
  <section>
    <h3 className="mb-1 text-meta font-semibold text-fg-muted">{title}</h3>
    <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-canvas p-3 font-mono text-meta">{text}</pre>
  </section>
);

export function AiInputTab({ chunk }: { chunk: ChunkDetail }) {
  const { ai, search } = chunk;
  if (!ai || search?.skipped) return <SkippedPanel reason={search?.skipped_reason ?? null} />;
  const messages = ai.rendered_messages ?? {};
  return (
    <div className="flex flex-col gap-3">
      <p className="text-fg-2">Model {ai.model ?? "unknown"}{ai.prompt_version_id && <> · prompt version <code className="font-mono">{ai.prompt_version_id}</code></>}</p>
      {Object.entries(messages).map(([key, value]) => (
        <Block key={key} title={key} text={typeof value === "string" ? value : JSON.stringify(value, null, 2)} />
      ))}
      {ai.input_asset_ids.length > 0 && (
        <section>
          <h3 className="mb-1 text-meta font-semibold text-fg-muted">Images sent</h3>
          <div className="flex flex-wrap gap-2">
            {ai.input_asset_ids.map((id) => (
              // eslint-disable-next-line @next/next/no-img-element -- served by the API, not an optimizable static asset
              <img key={id} src={`/api/v1/artifacts/${id}`} alt={`Input image ${id}`} className="max-h-40 rounded border border-line" />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export function AiOutputTab({ chunk }: { chunk: ChunkDetail }) {
  const { ai, search } = chunk;
  if (!ai || search?.skipped) return <SkippedPanel reason={search?.skipped_reason ?? null} />;
  const error = typeof ai.error === "string" ? ai.error : ai.error?.message;
  return (
    <div className="flex flex-col gap-3">
      {error && (
        <p role="alert" className="rounded-lg border border-error/40 p-3 text-error">
          Failed: {error}
        </p>
      )}
      {ai.output !== null && <JsonViewer value={ai.output} />}
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-fg-muted">Status</dt>
        <dd>{ai.status}</dd>
        <dt className="text-fg-muted">Duration</dt>
        <dd>{ai.duration_ms === null ? "n/a" : `${ai.duration_ms} ms`}</dd>
        <dt className="text-fg-muted">Cache hit</dt>
        <dd>{ai.cache_hit === null ? "n/a" : ai.cache_hit ? "Yes" : "No"}</dd>
        <dt className="text-fg-muted">Cost</dt>
        <dd>{ai.cost === null ? "unavailable" : `${ai.cost} ${ai.currency ?? ""}`.trim()}</dd>
      </dl>
      {ai.usage && <JsonViewer value={ai.usage} />}
      {Array.isArray(ai.warnings) && ai.warnings.length > 0 && <JsonViewer value={ai.warnings} />}
    </div>
  );
}
