import { defineConfig, devices } from "@playwright/test";

// Host ports of the compose stack; same env and defaults as compose.yaml.
const apiPort = process.env.API_PORT ?? "8000";
const webUrl = `http://localhost:${process.env.WEB_PORT ?? "3000"}`;
const ui = /ui\/.*\.spec\.ts/;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  // The stack specs share control files and one worker container, so two spec files must never run at once.
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://localhost:3100", trace: "retain-on-failure" },
  webServer: {
    // Serve the standalone output that ships; it needs static assets copied in (Next output docs).
    command: "npm run build && cp -r .next/static .next/standalone/.next/ && PORT=3100 node .next/standalone/server.js",
    url: "http://localhost:3100",
    reuseExistingServer: true,
    timeout: 240_000,
    env: { API_URL: `http://localhost:${apiPort}`, ENABLE_DEV_GALLERY: "1" },
  },
  projects: [
    {
      name: "desktop",
      testMatch: ui,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "tablet",
      testMatch: ui,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 } },
    },
    {
      name: "mobile",
      testMatch: ui,
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
    },
    {
      // Real compose stack on WEB_PORT (default 3000). It stops containers, so it runs only after the UI projects finish.
      name: "stack",
      testMatch: /stack\/.*\.spec\.ts/,
      testIgnore: /stack\/(knowledge-bases|documents|prompt-studio|configuration|run-setup|run-view|run-rerun|run-embedding-model|pipeline-live)\.spec\.ts/,
      dependencies: ["desktop", "tablet", "mobile"],
      use: { ...devices["Desktop Chrome"], baseURL: webUrl },
    },
    {
      // The KB spec stops the api too, so the stack projects run one after another, never in parallel.
      name: "stack-kb",
      testMatch: /stack\/knowledge-bases\.spec\.ts/,
      dependencies: ["stack"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-mobile",
      testMatch: /stack\/knowledge-bases\.spec\.ts/,
      dependencies: ["stack-kb"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      name: "stack-documents",
      testMatch: /stack\/documents\.spec\.ts/,
      dependencies: ["stack-mobile"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-documents-mobile",
      testMatch: /stack\/documents\.spec\.ts/,
      dependencies: ["stack-documents"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // The prompts spec restarts the api, so it too runs after the other stack projects.
      name: "stack-prompts",
      testMatch: /stack\/prompt-studio\.spec\.ts/,
      dependencies: ["stack-documents-mobile"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-prompts-mobile",
      testMatch: /stack\/prompt-studio\.spec\.ts/,
      dependencies: ["stack-prompts"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Restarts the api like the prompts spec, so it runs after it.
      name: "stack-config",
      testMatch: /stack\/configuration\.spec\.ts/,
      dependencies: ["stack-prompts-mobile"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-config-mobile",
      testMatch: /stack\/configuration\.spec\.ts/,
      dependencies: ["stack-config"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Needs the worker's test stages (APP_ENV=test RAG_TEST_STAGES=true) and restarts the worker, so it runs last.
      name: "stack-runs",
      testMatch: /stack\/(run-(setup|view|upload|rerun|embedding-model)|pipeline-live)\.spec\.ts/,
      dependencies: ["stack-config-mobile"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-runs-mobile",
      testMatch: /stack\/(run-(setup|view|upload|rerun)|pipeline-live)\.spec\.ts/,
      dependencies: ["stack-runs"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Real partition stage: needs a stack with RAG_TEST_STAGES off, so it never shares a stack session with the projects above.
      name: "stack-partition",
      testMatch: /stack-partition\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-partition-mobile",
      testMatch: /stack-partition\/.*\.spec\.ts/,
      dependencies: ["stack-partition"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Real summarize stage with the fake model (APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off).
      name: "stack-summarize",
      testMatch: /stack-summarize\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-summarize-mobile",
      testMatch: /stack-summarize\/.*\.spec\.ts/,
      dependencies: ["stack-summarize"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Real embed and index stages with the fake models (APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off).
      name: "stack-index",
      testMatch: /stack-index\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-index-mobile",
      testMatch: /stack-index\/.*\.spec\.ts/,
      dependencies: ["stack-index"],
      use: {
        ...devices["Pixel 7"],
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
        baseURL: webUrl,
      },
    },
    {
      // Real stages with the fake models (APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off): the pipeline explorer and chunk inspector at three widths.
      name: "stack-explorer",
      testMatch: /stack-explorer\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-explorer-tablet",
      testMatch: /stack-explorer\/.*\.spec\.ts/,
      dependencies: ["stack-explorer"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-explorer-mobile",
      testMatch: /stack-explorer\/.*\.spec\.ts/,
      dependencies: ["stack-explorer-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // Vector Explorer, raw search and PCA scatter against real Chroma with the fake models (APP_ENV=test RAG_FAKE_AI=1); stops and starts the chroma service in the desktop run.
      name: "stack-vectors",
      testMatch: /stack-vectors\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-vectors-tablet",
      testMatch: /stack-vectors\/.*\.spec\.ts/,
      dependencies: ["stack-vectors"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-vectors-mobile",
      testMatch: /stack-vectors\/.*\.spec\.ts/,
      dependencies: ["stack-vectors-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // Chat Playground against the real stack with the fake models (APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off) at three widths.
      name: "stack-chat",
      testMatch: /stack-chat\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-chat-tablet",
      testMatch: /stack-chat\/.*\.spec\.ts/,
      dependencies: ["stack-chat"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-chat-mobile",
      testMatch: /stack-chat\/.*\.spec\.ts/,
      dependencies: ["stack-chat-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // Evaluation datasets against the real stack; no model key needed (T16 makes no AI call). Creates its own uniquely named datasets.
      name: "stack-datasets",
      testMatch: /stack-datasets\/.*\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-datasets-tablet",
      testMatch: /stack-datasets\/.*\.spec\.ts/,
      dependencies: ["stack-datasets"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-datasets-mobile",
      testMatch: /stack-datasets\/.*\.spec\.ts/,
      dependencies: ["stack-datasets-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // Experiment Studio against the real stack with the fake models (APP_ENV=test RAG_FAKE_AI=1, RAG_TEST_STAGES off); no model key. workers: 1 keeps the three widths and the worker's run order apart.
      name: "stack-experiments",
      testMatch: /stack-experiments\/.*\.spec\.ts/,
      workers: 1,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-experiments-tablet",
      testMatch: /stack-experiments\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-experiments"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-experiments-mobile",
      testMatch: /stack-experiments\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-experiments-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // Experiment comparison against the real stack with the fake models (APP_ENV=test RAG_FAKE_AI=1); no model key. workers: 1 keeps the three widths apart.
      name: "stack-comparison",
      testMatch: /stack-comparison\/.*\.spec\.ts/,
      workers: 1,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-comparison-tablet",
      testMatch: /stack-comparison\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-comparison"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-comparison-mobile",
      testMatch: /stack-comparison\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-comparison-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    {
      // T19 sweep: every route in populated, empty and error states: no overflow, no serious axe violation, no executed payload; fake models, no key.
      name: "stack-sweep",
      testMatch: /stack-sweep\/.*\.spec\.ts/,
      workers: 1,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl },
    },
    {
      name: "stack-sweep-tablet",
      testMatch: /stack-sweep\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-sweep"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 }, baseURL: webUrl },
    },
    {
      name: "stack-sweep-mobile",
      testMatch: /stack-sweep\/.*\.spec\.ts/,
      workers: 1,
      dependencies: ["stack-sweep-tablet"],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: webUrl },
    },
    // Writes the README's results, screenshots and demo into the folder DOCS_CAPTURE names. On a stack with a key it makes paid calls.
    ...(process.env.DOCS_CAPTURE
      ? [{ name: "docs-capture", testMatch: /docs-capture\.spec\.ts/, use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: webUrl } }]
      : []),
  ],
});
