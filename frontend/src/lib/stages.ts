/** Backend stage order (`PIPELINE_ORDER` in backend/app/ingestion/pipeline.py). */
export const PIPELINE_ORDER = ["upload", "partition", "chunk", "classify", "summarize", "prepare_documents", "embed", "index", "validate"] as const;

/** One line per stage, taken from what the backend stage really does. */
export const STAGE_DOES: Record<(typeof PIPELINE_ORDER)[number], string> = {
  upload: "File stored and validated.",
  partition: "Splits the file into typed elements (title, text, table, image) with page and position.",
  chunk: "Groups elements into retrieval-sized chunks; keeps original text, tables and images.",
  classify: "Flags which chunks contain tables, images or formulas and need an AI summary.",
  summarize: "Writes a search-optimised text for multimodal chunks; text-only chunks need no model call.",
  prepare_documents: "Writes one row per chunk: the text to embed and its metadata, or the reason it is skipped.",
  embed: "Turns each document into a vector with the embedding model.",
  index: "Writes the vectors to this index version's ChromaDB collection.",
  validate: "Verifies the collection matches the database, then publishes the index version.",
};

export const stageLabel = (stage: string) => (stage.charAt(0).toUpperCase() + stage.slice(1)).replaceAll("_", " ");
