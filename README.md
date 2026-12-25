# RAG Studio

RAG Studio is a local-first app for asking questions about your own documents and seeing how each answer was made. You upload a document, watch it go through an ingestion pipeline (partition, chunk, summarize, embed, index), and chat with it. Citations open the original page, table or figure. Prompts and pipeline settings are edited in the UI and versioned, and experiments compare them on a fixed set of questions.

It runs in Docker Compose on one machine, for one user. It is also an engineering portfolio: this page says what the app does, how it is built, and where the evidence for each claim is.

## Quick start

You need Docker with Compose, and an OpenAI API key for summaries, chat and the evaluation judge.

```bash
./start.sh
```

On the first run this copies `.env.example` to `.env`; then it builds and starts everything. Add your key as `OPENAI_API_KEY` in `.env` and run it again. Without a key the app starts, but steps that call OpenAI do not work.

1. Open the UI at http://localhost:3000. The API is at http://localhost:8000, with a readiness report at [`/api/v1/ready`](http://localhost:8000/api/v1/ready) and interactive docs at [`/docs`](http://localhost:8000/docs).
2. In **Knowledge Bases**, create a knowledge base, open its documents and choose **Load sample paper**. It downloads "Attention Is All You Need" from arXiv and checks its SHA-256. The PDF is not in this repository.
3. Start an ingestion run and follow it in **Pipeline Explorer**.
4. Ask a question in **Chat Playground**.

For scripts and CI use `docker compose up -d --build --wait`. `API_PORT` and `WEB_PORT` change the ports; [docs/configuration.md](docs/configuration.md) lists every setting.

Measured on 2026-12-22 from a fresh clone with empty volumes and no API key (Apple M5 Max, Docker 29.10.1 with 8 CPUs and 8 GB of memory):

| Step | Time |
| --- | --- |
| `docker compose build --no-cache` | 141 s |
| First `./start.sh` after that build, until all six services were healthy | 20 s |
| `./start.sh -d --wait` again, nothing changed | 19 s |
| `./start.sh -d --wait` after a change to the backend code | 23 s |

The base images were already pulled and the Python package download cache was warm, so a first build on a new machine takes longer. The worker image is 8.33 GB, mostly PyTorch and the NVIDIA CUDA libraries it installs; the API image is 1.35 GB and the frontend image 215 MB.

## Architecture

```mermaid
flowchart LR
    browser([Browser])
    subgraph compose["Docker Compose"]
        frontend["frontend<br/>Next.js, port 3000"]
        api["api<br/>FastAPI, port 8000<br/>REST, SSE, chat answers"]
        redis["redis<br/>Celery broker only"]
        worker["worker<br/>Celery: ingestion, experiments,<br/>judge, model downloads"]
        chroma["chroma<br/>vectors, one collection<br/>per index variant"]
        embeddings["embeddings<br/>llama.cpp server<br/>GGUF models on CPU"]
        appdata[("app_data volume<br/>SQLite, uploads, artifacts")]
        models[("hf_models volume<br/>GGUF files")]
    end
    openai["OpenAI API<br/>chat, embeddings"]
    own["Your embedding server<br/>OpenAI-compatible, optional"]
    hub["Hugging Face Hub"]

    browser --> frontend -->|rewrites| api
    api -->|enqueue| redis --> worker
    api --> appdata
    worker --> appdata
    api --> chroma
    worker --> chroma
    api --> embeddings
    worker --> embeddings
    embeddings -->|read only| models
    worker -->|download| models
    hub --> worker
    api -->|model info| hub
    api --> openai
    worker --> openai
    api -.-> own
    worker -.-> own
```

Six services run in Compose ([`compose.yaml`](compose.yaml)). [docs/architecture.md](docs/architecture.md) has the ingestion and chat diagrams, the data model, and the reasons for SQLite.

## Features

| Screen | What you do there |
|---|---|
| Overview | See the recent runs, failures and stage timings of a knowledge base, and recent experiments |
| Knowledge Bases | Upload PDF, DOCX, HTML or TXT files (50 MB and 200 PDF pages by default); preview, version, download or delete them |
| Pipeline Configuration | Edit and version the ingestion, retrieval and generation settings |
| Pipeline Explorer | Follow a run stage by stage and inspect its elements, chunks and search texts |
| Vector Explorer | Look at the vectors and stored documents of an index |
| Chat Playground | Ask questions, open citations, and see what was retrieved |
| Prompt Studio | Edit, preview, compare and restore the prompts |
| Evaluations | Keep versioned question sets and read the metrics |
| Experiments | Run several configurations on the same questions |
| Embeddings | Download embedding models or connect your own server |

A file with the same checksum as an existing document is not stored twice without asking: the app offers to create a new version. Every route is listed in [docs/api.md](docs/api.md).

### Embedding models

There are three ways to embed, chosen per ingestion run. Each model builds its own index variant, so one document can be indexed by several of them. A question is always embedded with the model that built the index.

- **OpenAI.** Uses `OPENAI_API_KEY`; the default model is `text-embedding-3-small`.
- **A model hosted by the app.** In **Embeddings**, download a single GGUF file from Hugging Face, for example `CompendiumLabs/bge-small-en-v1.5-gguf`. The app prefers a Q8_0 file and pins the commit. The `embeddings` service, a [llama.cpp](https://github.com/ggml-org/llama.cpp) server in router mode, serves every downloaded model on the CPU ([why llama.cpp](docs/decisions.md#serving-in-app-models-with-llamacpp-2026-12-08)). Gated models need `HF_TOKEN` in `.env`.
- **Your own OpenAI-compatible server**, such as vLLM, Text Embeddings Inference (TEI) or Ollama. In **Embeddings > Connections > Add connection**, enter a name, the model name, an optional key, and the base URL as the API container reaches it, for example `http://host.docker.internal:8080/v1`. Saving sends one test request. The key stays on the server; responses only say whether one is set ([details](docs/decisions.md#connecting-an-openai-compatible-embedding-server-2026-12-08)).

Answers, summaries and the judge use OpenAI with all three.

One measured comparison: 2026-12-08, experiment `cc9b2815`, 4 questions, `top_k` 3, `gpt-6-luna` as answer model and judge, with only the index variant changed. All 8 rows succeeded and were judged.

| | OpenAI `text-embedding-3-small` | Local `hf:BAAI/bge-small-en-v1.5@5c38ec7` (TEI, Mac CPU) |
|---|---|---|
| recall@1, recall@3, MRR | 1.0 | 1.0 |
| citation validity, evidence accuracy | 1.0 | 1.0 |
| judge correctness, faithfulness | 1.0 | 1.0 |
| latency p50 / p95 | 3341 / 6271 ms | 1543 / 2024 ms |
| retrieval time per case | 560-1303 ms | 50-82 ms |
| query cost (answer calls) | $0.00065158 | $0.0006537 |

Four questions is a tiny sample and both models reach the maximum score, so this does not show which one retrieves better. It does show that retrieval was faster without a network call. Ingestion cost was not recorded for these runs (`rows_missing_cost`). The local model ran on a TEI server; the llama.cpp service came later and is not measured here.

## How it works

### Conditional summarization

Only chunks that contain a table, an image or a formula are sent to the model. A text-only chunk makes no model call and is indexed by its own text. The other chunks get one structured-output call each, which writes a description for search. Results are cached, and a retry repeats only the calls that failed.

Evidence: [`summarize.py`](backend/app/ingestion/summarize.py), and `test_text_only_stage_makes_zero_calls` in [`test_summarize_stage.py`](backend/tests/integration/test_summarize_stage.py). Reasons: [decisions](docs/decisions.md#t10-summarize).

### Searchable representations

What is searched and what is shown are stored separately. Chroma holds the search text: the original text for a text-only chunk, the generated description for the others. SQLite holds the original text, table HTML and image crops, which are never overwritten. Both use the same chunk id.

Evidence: [`index.py`](backend/app/ingestion/index.py) and [`test_index_documents.py`](backend/tests/unit/test_index_documents.py). Reasons: [decisions](docs/decisions.md#t11-embeddings-and-index-variants).

### Original evidence retrieval

A search hit is only a pointer. The app loads the original chunk from SQLite, checks that it belongs to this knowledge base and index, removes duplicates, and fits the evidence into a token and image budget. The answer model gets the original text, tables and images, not the generated descriptions. A citation is kept only if its source was sent to the model. If no evidence is found, the app replies with a fixed text and makes no answer call.

Evidence: [`context.py`](backend/app/retrieval/context.py), [`generate.py`](backend/app/retrieval/generate.py) and [`test_retrieval_evidence.py`](backend/tests/integration/test_retrieval_evidence.py). Reasons: [decisions](docs/decisions.md#t14-retrieval-and-evidence).

### Prompt versioning

The four kinds of prompt (search text, query rewrite, answer, judge) are edited in Prompt Studio, with a live preview and approximate token counts. Saving creates a new version, and so does restoring an old one. Database triggers reject changes to a saved version and its deletion.

Evidence: [`0003_prompts.py`](backend/migrations/versions/0003_prompts.py) and [`test_prompt_store.py`](backend/tests/integration/test_prompt_store.py). Reasons: [decisions](docs/decisions.md#prompt-studio-t05).

### Configuration snapshots

Each run points to a snapshot of what it used: settings, full prompt text, model names, library versions and prices. A snapshot is identified by the hash of its content and cannot be changed, so an old run stays readable after the settings change. Only listed fields are copied into it, and secrets are not among them.

Evidence: [`snapshots.py`](backend/app/snapshots.py) and [`test_config_immutability.py`](backend/tests/integration/test_config_immutability.py). Reasons: [decisions](docs/decisions.md#t06-configuration-and-snapshots).

### Evaluation methodology

- **Same questions for every configuration.** An experiment fixes its dataset version and settings when it is created. The included [Transformer paper dataset](docs/evaluation-datasets.md) has 24 questions on text, diagrams, formulas, tables, several sections at once, and things the paper does not answer.
- **Computed and judged metrics stay apart.** Recall@K, MRR, citation checks, latency, tokens and cost are computed from stored rows. Correctness and faithfulness come from a judge model that is not told which configuration it is scoring.
- **Missing is not zero.** A metric that cannot be computed is `null` with a reason.

The judge reads text and tables but not images. Formulas and a worked example: [docs/evaluation.md](docs/evaluation.md). Running a comparison: [docs/experiments.md](docs/experiments.md).

## Results on the Transformer paper

One real run on 2026-12-22 with `gpt-6-luna` for summaries, answers and judging, and `text-embedding-3-small` for the index. It compares two versions of the answer prompt over the same index: v2 adds "answer in at most three sentences" to v1. Each version answered the same 24 questions once.

<!-- results:start -->
| Metric (n / denominator) | Answer prompt v1 | Answer prompt v2 |
| --- | --- | --- |
| Recall@8 | 0.968254 (21/21) | 0.968254 (21/21) |
| MRR | 0.920635 (21/21) | 0.920635 (21/21) |
| Evidence accuracy | 0.717949 (21/39) | 0.736842 (21/38) |
| Correct abstention, structural | 0 (3/3) | 0 (3/3) |
| Correct abstention, judge | 0 (3/3) | 0.333333 (3/3) |
| Correctness, judge | 0.854167 (24/24) | 0.875 (24/24) |
| Faithfulness, judge | 1 (24/24) | 1 (24/24) |
| Latency p95, ms | 20,368 (24/24) | 3,985 (24/24) |
<!-- results:end -->

n is the number of answers measured. The denominator is what the value divides by: answers, or citations for the two citation metrics.

- **Neither prompt is shown to be better.** 24 questions, asked once, are too few for that, and the judge is the same model that wrote the answers.
- **Abstention is the weak spot.** The paper does not answer 3 of the 24 questions. All six answers to them say so in words, but they also cite sources, so the structural check counted none of them as an abstention. The judge flagged one.
- **The first ingestion failed.** 5 of 12 summaries hit the output token limit of 1024. The default is now 4096, and the second ingestion completed with 12 of 12.
- **Cost.** The app recorded $0.068 for 123 chat model calls. 5 of those calls were cut off, and the app stores no usage for them, so their cost is missing from the total.

[docs/results.md](docs/results.md) has every metric, the hashes, the models and the prices. The raw [export](docs/results/transformer-v1.json) has every answer.

![Experiment results: both answer prompt versions side by side](docs/screenshots/experiment-results.png)

## Screens

All pictures come from that run. A [29-second recording](docs/demo/prompt-to-evaluation.webm) goes from a prompt change to the experiment results and a cited answer. If GitHub does not play it on the file page, download it (3.7 MB, WebM) and open it in a browser.

| | |
|---|---|
| ![Pipeline Explorer](docs/screenshots/pipeline-explorer.png) Pipeline Explorer: the run, stage by stage | ![Chunk inspector](docs/screenshots/chunk-inspector.png) Chunk inspector: the original next to its search text |
| ![Chat Playground](docs/screenshots/chat-citation.png) Chat Playground: an answer and its cited source | ![Prompt Studio](docs/screenshots/prompt-diff.png) Prompt Studio: two versions compared |
| ![Vector Explorer](docs/screenshots/vector-explorer.png) Vector Explorer: the vectors of an index | ![Overview](docs/screenshots/overview.png) Overview: recent runs and experiments |

On a phone: [experiment results](docs/screenshots/experiment-results-mobile.png).

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| [SQLite in WAL mode](docs/architecture.md#why-sqlite) | No database server; one file | One writer at a time; local disk only |
| [Celery worker for ingestion](docs/decisions.md#t07-async-pipeline-execution) | Heavy parsing does not block the API | Redis and a second large image |
| [Chat answers run in the API process](docs/decisions.md#t15-chat-2026-12-01) | Simple streaming to the browser | A restart interrupts the answer, which can be retried; one API process only |
| [Search text separate from the original](docs/decisions.md#t11-embeddings-and-index-variants) | Tables and figures can be found by meaning | One model call for each such chunk |
| [One index per embedding model and settings](docs/decisions.md#t11-embeddings-and-index-variants) | Old indexes stay usable and comparable | More disk space and embedding calls |
| [llama.cpp on the CPU](docs/decisions.md#serving-in-app-models-with-llamacpp-2026-12-08) | Local embeddings with no GPU or extra setup | GGUF models only |

[docs/decisions.md](docs/decisions.md) has the full list with reasons and version pins.

## Limitations

- In the published run the structural check counted no abstention on the 3 unanswerable questions, for either answer prompt: the answers decline in words but also cite sources. The answer prompt now asks for an explicit refusal, which is shown without citations; in a later small run it refused all 8 unanswerable questions and none of the 23 others ([`docs/spike.md`](docs/spike.md#real-refusal-check)).
- The results come from one paper, 24 questions and one run.
- Document text and images, questions and evidence are sent to OpenAI for summaries, answers and judging.
- There is no login. Run it on your own machine and do not expose it to the internet.
- A valid citation shows that the source was sent to the model. It does not prove that the source supports the sentence.
- Retrieval is vector search only: no keyword search and no reranking.
- Formulas in chat answers can show as raw LaTeX.
- Formula detection was tuned on 7 equation lines from one paper.
- Keys for your own embedding servers are stored as plain text in the server's database.
- There is no backup or restore function.

[docs/limitations.md](docs/limitations.md) has the full list.

## Tests

```bash
cd backend && uv sync --frozen && uv run pytest    # unit tests, no network
cd backend && uv run pytest -m integration         # needs Redis and Chroma
cd frontend && npm ci && npm test                  # Vitest
cd frontend && npm run e2e                         # Playwright
```

[CI](.github/workflows/ci.yml) runs the backend lint, unit and integration tests, and the frontend lint, type check, unit tests and build. It does not run Playwright or start the full stack. Tests that call OpenAI are marked `live` and need a key. [docs/test-matrix.md](docs/test-matrix.md) maps requirements to tests, and [docs/spike.md](docs/spike.md) records early measurements.

The [spec](RAG_STUDIO_SPEC.md), the [tickets](docs/tickets/README.md) and the [engineering instructions](AGENTS.md) show how the project was built.

## Licence

RAG Studio is licensed under the [GNU Affero General Public License, version 3 only](LICENSE) (`AGPL-3.0-only`). If you run a modified version as a network service, the licence requires you to offer its source code to the users of that service.

Dependencies keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), including a note to read before you distribute a built worker image. The sample paper is not part of this repository and is not covered by its licence.
