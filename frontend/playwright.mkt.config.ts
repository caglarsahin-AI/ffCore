import { defineConfig, devices } from "@playwright/test";

// mkt-ekran: the marketing screenshots, in Turkish with the fictional data of `make seed-mkt`
// (tests/mkt/seed.py); `-e MKT_LOCALE=en` takes the English cut (mkt24) on an English-seeded stack. A suite of its own: the normal config's testDir is tests/e2e, so neither
// `playwright test` nor the gate lists these files. Runs in the compose `e2e` service:
//   ... run --rm --name erp.ornek.local -e MKT_PASSWORD -v "$MKT_SCREENS_HOST_DIR":/screens \
//       -e E2E_SCREENSHOT_DIR=/screens e2e npx playwright test -c playwright.mkt.config.ts
// (docs/onyuz.md "Marketing screenshots"). The images go to a directory outside the
// repository (FOLLOWUP-254), never committed.
const PORT = 3000;

export default defineConfig({
  testDir: "tests/mkt",
  globalSetup: "./tests/mkt/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  forbidOnly: true,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${PORT}`,
    locale: process.env.MKT_LOCALE === "en" ? "en-US" : "tr-TR",
    timezoneId: "Europe/Istanbul",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } }],
  webServer: {
    command: `npm run build && npm run start -- -p ${PORT}`,
    url: `http://localhost:${PORT}/login`,
    timeout: 300_000,
    reuseExistingServer: false,
    env: { FFCORE_BACKEND_URL: process.env.FFCORE_BACKEND_URL ?? "", NEXT_TELEMETRY_DISABLED: "1" },
  },
});
