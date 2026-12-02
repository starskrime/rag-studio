import { JsonViewer } from "@/components/json-viewer";
import type { ExperimentDetail } from "@/lib/experiments";

/** The frozen manifest exactly as stored: later edits to prompts, configs or datasets never show here. */
export function ManifestTab({ detail }: { detail: ExperimentDetail }) {
  return (
    <section aria-label="Manifest" className="flex flex-col gap-3 rounded-md border border-line bg-panel p-3">
      <h2 className="text-meta font-bold text-fg">Manifest</h2>
      <dl className="grid gap-x-4 gap-y-1 text-meta text-fg-2 md:grid-cols-[auto_1fr]">
        <dt className="text-fg-muted">Manifest hash</dt>
        <dd className="break-all font-mono">{detail.manifest_hash}</dd>
        <dt className="text-fg-muted">Source manifest hash</dt>
        <dd className="break-all font-mono">{detail.source_manifest_hash}</dd>
        <dt className="text-fg-muted">Dataset version</dt>
        <dd className="break-all font-mono">{detail.dataset_version_id}</dd>
      </dl>
      <JsonViewer value={detail.manifest} />
    </section>
  );
}
