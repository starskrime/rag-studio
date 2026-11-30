import { ErrorState } from "@/components/error-state";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { PreviewResult, Purpose } from "@/lib/prompts";

/** Variables and the rendered messages of the draft, with sample values for anything not supplied. */
export function PreviewPanel({
  purpose,
  preview,
  error,
  onRetry,
}: {
  purpose: Purpose;
  preview?: PreviewResult;
  error: ApiError | null;
  onRetry: () => void;
}) {
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (!preview) return <Skeleton aria-busy="true" className="h-40" />;

  const { rendered, token_estimate: tokens } = preview;
  return (
    <div className="flex flex-col gap-4">
      <section aria-label="Variables" className="flex flex-col gap-2">
        <h2 className="font-semibold">Variables</h2>
        <ul className="flex flex-col gap-1.5">
          {preview.variables.map((variable) => (
            <li key={variable.name} className="flex flex-col gap-0.5">
              <span className="flex flex-wrap items-center gap-1.5">
                <code className="font-mono">{variable.name}</code>
                {variable.required && <Badge variant="outline">required</Badge>}
                {variable.untrusted && <Badge variant="outline">untrusted</Badge>}
              </span>
              <span className="text-meta text-fg-muted">
                {purpose.variables.find((entry) => entry.name === variable.name)?.description}
              </span>
            </li>
          ))}
        </ul>
        {preview.sample_values_used.length > 0 && (
          <p className="text-meta text-fg-muted">
            Sample values used for: {preview.sample_values_used.join(", ")}
          </p>
        )}
      </section>
      <section aria-label="Rendered preview" className="flex flex-col gap-2">
        <h2 className="font-semibold">Rendered</h2>
        {rendered ? (
          (["system", "user"] as const).map((field) => (
            <div key={field} className="flex flex-col gap-1">
              <p className="text-meta text-fg-muted">{field === "system" ? "System" : "User"}</p>
              <pre className="max-h-64 overflow-auto rounded-lg border border-line bg-card p-3 font-mono text-meta whitespace-pre-wrap break-words">
                {rendered[field]}
              </pre>
            </div>
          ))
        ) : (
          <p className="text-fg-2">{preview.token_estimate_unavailable_reason}</p>
        )}
        {tokens ? (
          <p className="text-meta text-fg-2">
            {tokens.total} tokens {tokens.approximate && "(approximate)"} · system {tokens.system} · user {tokens.user}
          </p>
        ) : (
          rendered && <p className="text-meta text-fg-muted">Token estimate unavailable: {preview.token_estimate_unavailable_reason}</p>
        )}
      </section>
    </div>
  );
}
