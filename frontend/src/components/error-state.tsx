import { Button } from "@/components/ui/button";

export function ErrorState({
  error,
  onRetry,
}: {
  error: { message: string; correlationId: string };
  onRetry: () => void;
}) {
  return (
    <div role="alert" className="flex flex-col items-start gap-2 rounded-lg border border-error/40 bg-card p-4">
      <p className="font-semibold text-error">{error.message}</p>
      <p className="text-meta text-fg-muted">
        Correlation ID <code className="font-mono text-fg-2">{error.correlationId}</code>
      </p>
      <Button variant="outline" size="sm" className="max-md:h-10" onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}
