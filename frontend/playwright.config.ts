import { defineConfig, devices } from "@playwright/test";

const ui = /ui\/.*\.spec\.ts/;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  reporter: "list",
  use: { baseURL: "http://localhost:3100", trace: "retain-on-failure" },
  webServer: {
    // Serve the standalone output that ships; it needs static assets copied in (Next output docs).
    command: "npm run build && cp -r .next/static .next/standalone/.next/ && PORT=3100 node .next/standalone/server.js",
    url: "http://localhost:3100",
    reuseExistingServer: true,
    timeout: 240_000,
    env: { API_URL: "http://localhost:8000", ENABLE_DEV_GALLERY: "1" },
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
      // Real compose stack on :3000. It stops containers, so it runs only after the UI projects finish.
      name: "stack",
      testMatch: /stack\/.*\.spec\.ts/,
      testIgnore: /stack\/(knowledge-bases|documents)\.spec\.ts/,
      dependencies: ["desktop", "tablet", "mobile"],
      use: { ...devices["Desktop Chrome"], baseURL: "http://localhost:3000" },
    },
    {
      // The KB spec stops the api too, so the stack projects run one after another, never in parallel.
      name: "stack-kb",
      testMatch: /stack\/knowledge-bases\.spec\.ts/,
      dependencies: ["stack"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: "http://localhost:3000" },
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
        baseURL: "http://localhost:3000",
      },
    },
    {
      name: "stack-documents",
      testMatch: /stack\/documents\.spec\.ts/,
      dependencies: ["stack-mobile"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: "http://localhost:3000" },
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
        baseURL: "http://localhost:3000",
      },
    },
  ],
});
