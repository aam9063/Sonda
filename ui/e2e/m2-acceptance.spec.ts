// M2 acceptance (BRIEF.md, section 10): the radar paints the rings, a click
// shows the node's claims with tag and anchor, re-verify flips a halo after the
// anchored file changes, and prefers-reduced-motion removes the sweep.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

const REPO_ROOT = path.resolve(import.meta.dirname, "..", "..");
const FIXTURE_REPO = path.join(REPO_ROOT, "testdata", "fixture-shop", "repo");
const TARGET_FILE = path.join(FIXTURE_REPO, "app", "main.py");
const TARGET_NODE_ID = "app/main.py";
const TARGET_ANCHOR = "app/main.py:13-15";
const TAG_CONFIRMED = "Confirmada";
const FRESHNESS_FRESH = "Fresca";
const FRESHNESS_STALE = "Caducada";
const OUTCOME_NONE = "Sin afirmaciones caducadas en este nodo";
const OUTCOME_STALE = "1 afirmaciones caducadas en este nodo";
const TARGET_LINE = '    return {"status": "ok"}';
const TARGET_LINE_MUTATED = '    return {"status": "ok"}  # mutated by the e2e acceptance run';

let consoleErrors: string[] = [];

test.beforeEach(({ page }) => {
  consoleErrors = [];
  page.on("console", (message) => {
    if (message.type() !== "error") {
      return;
    }
    consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => {
    consoleErrors.push(`uncaught page error: ${String(error)}`);
  });
});

test.afterEach(() => {
  expect(consoleErrors, "the app must not log browser console errors").toEqual([]);
});

function nodeLocator(page: Page, nodeId: string): Locator {
  return page.locator(`[data-testid="radar-node"][data-node-id="${nodeId}"]`);
}

function haloLocator(page: Page, nodeId: string): Locator {
  return page.locator(`[data-testid="radar-node-halo"][data-node-id="${nodeId}"]`);
}

test("the radar paints rings 1 to 4 and at least one node", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("radar")).toBeVisible();
  for (const ring of [1, 2, 3, 4] as const) {
    await expect(page.getByTestId(`radar-ring-${String(ring)}`)).toBeVisible();
  }
  await expect(page.getByTestId("radar-node").first()).toBeVisible();
});

test("clicking a node shows its claims with tag and anchor", async ({ page }) => {
  await page.goto("/");
  await nodeLocator(page, TARGET_NODE_ID).click();

  const panel = page.getByTestId("evidence-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByTestId("evidence-no-selection")).toHaveCount(0);
  const claims = panel.getByTestId("evidence-claim");
  await expect(claims.first()).toBeVisible();

  const healthClaim = claims.filter({ hasText: TARGET_ANCHOR });
  await expect(healthClaim).toHaveCount(1);
  await expect(healthClaim.getByTestId("evidence-claim-tag")).toContainText(TAG_CONFIRMED);
  await expect(healthClaim.getByTestId("evidence-claim-anchor")).toHaveText(TARGET_ANCHOR);
});

test("the re-verify action reports the node's current freshness", async ({ page }) => {
  await page.goto("/");
  await nodeLocator(page, TARGET_NODE_ID).click();

  const freshness = page.getByTestId("evidence-claim-freshness").first();
  await expect(freshness).toContainText(FRESHNESS_FRESH);

  await page.getByTestId("evidence-reverify").click();

  await expect(page.getByTestId("evidence-outcome")).toHaveText(OUTCOME_NONE);
  await expect(freshness).toContainText(FRESHNESS_FRESH);
});

test("re-verify flips the node to stale after the anchored file is mutated", async ({ page }) => {
  const original = readFileSync(TARGET_FILE, "utf8");
  if (!original.includes(TARGET_LINE)) {
    throw new Error(`the fixture line to mutate is missing from ${TARGET_FILE}`);
  }
  writeFileSync(TARGET_FILE, original.replace(TARGET_LINE, TARGET_LINE_MUTATED), "utf8");
  try {
    await page.goto("/");
    await nodeLocator(page, TARGET_NODE_ID).click();

    const freshness = page.getByTestId("evidence-claim-freshness").first();
    await expect(freshness).toContainText(FRESHNESS_FRESH);

    await page.getByTestId("evidence-reverify").click();

    await expect(page.getByTestId("evidence-outcome")).toHaveText(OUTCOME_STALE);
    await expect(freshness).toContainText(FRESHNESS_STALE);
    await expect(haloLocator(page, TARGET_NODE_ID)).toBeVisible();
  } finally {
    writeFileSync(TARGET_FILE, original, "utf8");
    // A scan never resets the freshness of a claim id it already knows (I-3:
    // only re-running the producing rule can), so the repeatable reset is the
    // deterministic fixture generator.
    execFileSync("uv", ["run", "python", "scripts/make_fixture.py"], { cwd: REPO_ROOT });
  }
});

test("prefers-reduced-motion removes the sweep while the radar still renders", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");

  await expect(page.getByTestId("radar-node").first()).toBeVisible();
  await expect(page.getByTestId("radar-sweep")).toHaveCount(0);
});

test("the table view lists one row per node and selecting a row opens the panel", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByTestId("radar-node").first()).toBeVisible();
  const nodeCount = await page.getByTestId("radar-node").count();
  expect(nodeCount).toBeGreaterThan(0);

  await page.getByTestId("view-table").click();
  const table = page.getByTestId("table-view");
  await expect(table).toBeVisible();
  const rows = table.getByTestId("table-row");
  await expect(rows).toHaveCount(nodeCount);

  const targetRow = table.locator(`[data-node-id="${TARGET_NODE_ID}"]`);
  await targetRow.click();
  await targetRow.press("Enter");

  const panel = page.getByTestId("evidence-panel");
  await expect(panel).toBeVisible();
  await expect(panel.getByTestId("evidence-claim-anchor").first()).toContainText(TARGET_NODE_ID);
});
