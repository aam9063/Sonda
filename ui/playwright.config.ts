// Playwright runs the real stack: a built UI served by `sonda open` on the fixture.
import { existsSync } from "node:fs";
import path from "node:path";

import { defineConfig } from "@playwright/test";

const REPO_ROOT = path.resolve(import.meta.dirname, "..");
const FIXTURE_REPO = path.join(REPO_ROOT, "testdata", "fixture-shop", "repo");
// Dedicated e2e port so a manual `sonda open` on the default 7777 is never reused.
const PORT = 7877;
const BASE_URL = `http://127.0.0.1:${String(PORT)}/`;

if (!existsSync(path.join(FIXTURE_REPO, ".git"))) {
  throw new Error(
    `the fixture repository is missing at ${FIXTURE_REPO}: run "uv run python scripts/make_fixture.py" from the repository root first`,
  );
}

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  outputDir: "e2e/artifacts",
  use: {
    baseURL: BASE_URL,
    screenshot: "only-on-failure",
  },
  webServer: {
    command: `uv run sonda open testdata/fixture-shop/repo --no-browser --ui-dir ui/dist --port ${String(PORT)}`,
    cwd: REPO_ROOT,
    url: BASE_URL,
    timeout: 120_000,
    reuseExistingServer: !process.env.CI,
  },
});
