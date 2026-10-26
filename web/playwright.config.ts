import { defineConfig } from "@playwright/test";

const E2E_PORT = process.env.TAS_E2E_PORT ?? "18765";
const defaultBase = `http://127.0.0.1:${E2E_PORT}`;

function resolveBaseURL(): string {
  const fromEnv = process.env.PLAYWRIGHT_BASE_URL;
  if (fromEnv?.includes(":8765")) {
    throw new Error(
      "Refusing PLAYWRIGHT_BASE_URL on port 8765 — use the hermetic e2e server (see playwright.config.ts).",
    );
  }
  return fromEnv ?? defaultBase;
}

const baseURL = resolveBaseURL();

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  use: {
    baseURL,
    trace: "on-first-retry",
  },
  webServer:
    process.env.PLAYWRIGHT_SKIP_WEBSERVER || process.env.PLAYWRIGHT_BASE_URL?.includes("5173")
      ? process.env.PLAYWRIGHT_BASE_URL?.includes("5173")
        ? {
            command: "npm run dev -- --host 127.0.0.1 --port 5173",
            url: "http://127.0.0.1:5173",
            reuseExistingServer: true,
            timeout: 120_000,
          }
        : undefined
      : {
          command: `python ../scripts/e2e_serve.py --host 127.0.0.1 --port ${E2E_PORT}`,
          url: `${baseURL}/api/system/health`,
          reuseExistingServer: false,
          timeout: 120_000,
          stdout: /READY/,
        },
});
