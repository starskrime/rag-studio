import { useQuery } from "@tanstack/react-query";
import { apiFetch, json, type ApiError } from "@/lib/api";
import type { LaunchInput } from "@/lib/runs";

export type Sample = {
  id: string;
  status: "running" | "completed" | "failed";
  pages_sampled: number | null;
  page_count: number | null;
  counts: { elements?: number; by_category?: Record<string, number> } | null;
  error: { code: string; message: string; correlation_id: string | null } | null;
  elements: { category: string; page: number | null; text: string }[];
};

const POLL_MS = 1500;
const startSample = (input: LaunchInput) =>
  apiFetch<Sample>("/partition-samples", json("POST", { document_version_id: input.documentVersionId, config_version_id: input.configVersionId, partition: input.overrides?.partition, visual_association: input.overrides?.visual_association }));

/** "pages 1-2 of 3", or the whole file when the format has no pages. */
export const sampleScope = (sample: Pick<Sample, "pages_sampled" | "page_count">) =>
  sample.page_count == null ? "the whole file (this format has no pages)" : `pages 1-${sample.pages_sampled} of ${sample.page_count}`;

/** The sample partition for these partition inputs: the POST is idempotent per version and settings, so it runs once per distinct inputs; then the row is polled until it ends. `refetch` re-POSTs, which restarts a failed sample. */
export function usePartitionSample(input: LaunchInput | null, enabled: boolean) {
  const key = JSON.stringify([input?.documentVersionId, input?.configVersionId, input?.overrides?.partition, input?.overrides?.visual_association]);
  const started = useQuery<Sample, ApiError>({ queryKey: ["partition-sample-start", key], queryFn: () => startSample(input as LaunchInput), enabled: enabled && !!input, retry: false, staleTime: Infinity });
  const polled = useQuery<Sample, ApiError>({
    queryKey: ["partition-sample", started.data?.id],
    queryFn: () => apiFetch<Sample>(`/partition-samples/${started.data?.id}`),
    enabled: !!started.data,
    refetchInterval: (query) => ((query.state.data ?? started.data)?.status === "running" ? POLL_MS : false),
    retry: false,
  });
  const sample = polled.data ?? started.data;
  return { sample, error: started.error ?? polled.error, restart: () => void started.refetch().then(() => polled.refetch()) };
}
