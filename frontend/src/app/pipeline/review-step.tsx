import { getPath, type Json } from "@/lib/config";
import { PIPELINE_ORDER, STAGE_DOES, stageLabel } from "@/lib/stages";

// The one setting each stage reads that decides its behaviour, from the resolved snapshot (null where the stage has no setting).
const KEY_SETTING: Partial<Record<(typeof PIPELINE_ORDER)[number], (config: Json) => string>> = {
  partition: (c) => `${getPath(c, "partition.strategy")} strategy`,
  chunk: (c) => `${getPath(c, "chunking.strategy")} chunking`,
  summarize: (c) => `model ${getPath(c, "summarization.model")}`,
  embed: (c) => `model ${getPath(c, "embedding.model")}, ${getPath(c, "embedding.dimensions") ?? "default"} dimensions`,
  index: (c) => `${getPath(c, "vector_index.distance_metric")} distance`,
};

/** The stages this run executes after the upload (the backend plan), each with what it does and its key setting. */
export function ReviewStep({ canonical }: { canonical: Json | undefined }) {
  const config = getPath(canonical, "config.effective");
  return (
    <ol aria-label="Stages that will run" className="flex flex-col gap-2">
      {PIPELINE_ORDER.slice(1).map((stage, index) => (
        <li key={stage} className="rounded-md border border-line bg-card px-3 py-2">
          <p className="font-medium text-fg">
            {index + 1}. {stageLabel(stage)}
            {config !== undefined && KEY_SETTING[stage] && <span className="ml-2 font-normal text-fg-2">{KEY_SETTING[stage](config)}</span>}
          </p>
          <p className="text-meta text-fg-2">{STAGE_DOES[stage]}</p>
        </li>
      ))}
    </ol>
  );
}
