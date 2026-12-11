// Playwright runs the real stack: a built UI served by `sonda open` on the fixture.
import { existsSync } from "node:fs";
import path from "node:path";

import { defineConfig } from "@playwright/test";

const REPO_ROOT = path.resolve(import.meta.dirname, "..");
const FIXTURE_REPO = path.join(REPO_ROOT, "testdata", "fixture-shop", "repo");
// Dedicated e2e port so a manual `sonda open` on the default 7777 is never reused.
const PORT = 7877;
const BASE_URL = `http://127.0.0.1:${String(PORT)}/`;

// The green line of S2 needs its own server: the red-net spec needs the second
// reply to fail and the green mission needs it to pass, so one scripted
// provider cannot serve both. Every mission request builds a fresh provider
// from the environment, and a fresh provider always starts at reply 0, so the
// approve request reads the same first reply as the start request. The first
// reply therefore carries both the locate answer and the proposal: the extra
// keys of either schema are ignored, so one object validates as both.

// The M4 mission acceptance runs against the fake provider: no network and no
// key. Replies are separated by \x1f, exactly as tests/api/test_api_missions.py
// does. Each mission request builds a fresh provider from these variables, so
// every started mission consumes the same two replies: the first answers the
// locate step, the second writes a characterisation test scripted to fail,
// which is how the engine stops the mission with red_net (S2, I-6).
const RED_NET_TEST = [
  "from pathlib import Path",
  "",
  "",
  "def test_health_pins_status_ok() -> None:",
  '    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(',
  '        encoding="utf-8"',
  "    )",
  "    assert '\"status\": \"ok\"' not in source, (",
  "        \"the pin claims /health moved away from ok, but it still answers ok\"",
  "    )",
  "",
].join("\n");
const FAKE_LOCATE_REPLY = JSON.stringify({
  target: "app/main.py",
  reason: "the health endpoint lives here",
});
const FAKE_RED_NET_REPLY = JSON.stringify({
  path: "tests/test_characterisation.py",
  content: RED_NET_TEST,
  rationale: "a pin scripted wrong on purpose: this mission must stop with red_net",
});

// The green mission's characterisation test pins the /health endpoint as it is
// (the same pin the red-net test writes, inverted), so it passes on the
// untouched worktree and survives the README proposal untouched.
const GREEN_NET_TEST = [
  "from pathlib import Path",
  "",
  "",
  "def test_health_pins_status_ok() -> None:",
  '    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(',
  '        encoding="utf-8"',
  "    )",
  "    assert '\"status\": \"ok\"' in source, (",
  "        \"the /health endpoint must answer ok\"",
  "    )",
  "",
].join("\n");
const GREEN_LOCATE_AND_PROPOSAL_REPLY = JSON.stringify({
  target: "app/main.py",
  reason: "the health endpoint lives here",
  summary: "refresh the readme",
  edits: [
    {
      path: "README.md",
      content: "# Fixture shop\n\nRefreshed by an accepted mission.\n",
    },
  ],
});
const GREEN_NET_REPLY = JSON.stringify({
  path: "tests/test_characterisation.py",
  content: GREEN_NET_TEST,
  rationale: "pins the health endpoint status",
});

// The board spec for the green line reads this to reach the second server.
const GREEN_PORT = 7878;
export const GREEN_BASE_URL = `http://127.0.0.1:${String(GREEN_PORT)}/`;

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
  webServer: [
    {
      command: `uv run sonda open testdata/fixture-shop/repo --no-browser --ui-dir ui/dist --port ${String(PORT)}`,
      cwd: REPO_ROOT,
      url: BASE_URL,
      timeout: 120_000,
      reuseExistingServer: !process.env.CI,
      env: {
        ...process.env,
        SONDA_LLM_PROVIDER: "fake",
        SONDA_LLM_FAKE_REPLIES: [FAKE_LOCATE_REPLY, FAKE_RED_NET_REPLY].join("\x1f"),
      },
    },
    {
      command: `uv run sonda open testdata/fixture-shop/repo --no-browser --ui-dir ui/dist --port ${String(GREEN_PORT)}`,
      cwd: REPO_ROOT,
      url: GREEN_BASE_URL,
      timeout: 120_000,
      reuseExistingServer: !process.env.CI,
      env: {
        ...process.env,
        SONDA_LLM_PROVIDER: "fake",
        SONDA_LLM_FAKE_REPLIES: [GREEN_LOCATE_AND_PROPOSAL_REPLY, GREEN_NET_REPLY].join("\x1f"),
      },
    },
  ],
});
