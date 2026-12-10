// M4 acceptance (BRIEF.md, section 10, odd/tasks/m4-missions.md T9): a mission
// with a red net stops before the approval gate, showing the red_net reason and
// no approve action. The command bar is covered because it is the palette that
// seeds missions and switches views (S9).
//
// S2 also asks for a mission that ends with a branch in a worktree, a green net
// and a receipt on the fixture. Both engine and fixture sides are proven:
// the generated suite collects and passes under the sandbox interpreter, the
// derived Angular command exits 0 through the stub the fixture ships in
// web/node_modules/.bin/ng with verifyDepsBeforeRun: false, the sandbox
// resolves a Windows .cmd shim through PATH, and the T9 probe walked a real
// mission on this fixture to `receipt` by command (odd/tasks/m4-missions.md).
// The third test drives the same path through the board on the dedicated green
// server of playwright.config.ts.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, rmSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { GREEN_BASE_URL } from "../playwright.config";

const REPO_ROOT = path.resolve(import.meta.dirname, "..", "..");
const FIXTURE_REPO = path.join(REPO_ROOT, "testdata", "fixture-shop", "repo");

// The accepted mission this test must clean up, captured as soon as the board
// names its paths, so afterEach can restore the fixture even after a failure.
let greenMission: { worktree: string; branch: string; recordDir: string } | null = null;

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

function stepLocator(page: Page, name: string) {
  return page.locator(`[data-testid="mission-step"][data-step-name="${name}"]`);
}

// The mission this test starts is terminal the moment the engine stops it
// (state stopped), so there is nothing left to discard and the worktree is
// already removed. A run-unique token keeps the mission branch `sonda/<slug>`
// free: the engine keeps the branch after removing the worktree, so a repeat
// run must never collide with the branch a previous run left behind.
test("a mission with a red net stops before the approval gate", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("radar-node").first()).toBeVisible();
  await expect(page.getByTestId("mission-board")).toBeVisible();

  const token = Date.now().toString(36);
  await page.getByTestId("mission-intent").fill(`e2e red net ${token}`);
  await page.getByTestId("mission-start").click();

  // The engine walks the whole start synchronously inside the POST and the net
  // step runs pytest inside a fresh worktree, so the stop can take seconds:
  // one generous wait instead of retries.
  const stopReason = page.getByTestId("mission-stop-reason");
  await expect(stopReason).toContainText("red_net", { timeout: 120_000 });

  // The steps painted by the SSE replay must match the stop: locating and
  // impact passed, the net failed, and the proposal never opened its gate.
  await expect(stepLocator(page, "locating")).toHaveAttribute("data-state", "passed");
  await expect(stepLocator(page, "impact")).toHaveAttribute("data-state", "passed");
  await expect(stepLocator(page, "net")).toHaveAttribute("data-state", "failed");
  await expect(stepLocator(page, "proposal")).toHaveAttribute("data-state", "pending");

  // A stopped mission is terminal: nobody can approve or discard it, and no
  // receipt path can exist.
  await expect(page.getByTestId("mission-approve")).toBeDisabled();
  await expect(page.getByTestId("mission-discard")).toBeDisabled();
  await expect(page.getByTestId("mission-receipt")).toHaveCount(0);
});

test("the command bar switches views and closes without starting a mission", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByTestId("radar-node").first()).toBeVisible();

  await page.keyboard.press("ControlOrMeta+k");
  const palette = page.getByTestId("command-bar");
  await expect(palette).toBeVisible();
  await expect(page.getByTestId("command-bar-input")).toBeFocused();

  await page.getByTestId("command-bar-input").fill("table");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("table-view")).toBeVisible();
  await expect(palette).toHaveCount(0);

  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByTestId("command-bar")).toBeVisible();
  await page.getByTestId("command-bar-hint-radar").click();
  // The hint only fills the input: Enter must be pressed from the input so the
  // form submits (on a focused button Enter is that button's click).
  await page.getByTestId("command-bar-input").click();
  await expect(page.getByTestId("command-bar-input")).toHaveValue("radar");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("radar")).toBeVisible();
  await expect(page.getByTestId("command-bar")).toHaveCount(0);

  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByTestId("command-bar")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("command-bar")).toHaveCount(0);
});

// S2, acceptance line 1, green path. Proven by command first (T9 probe in
// odd/tasks/m4-missions.md): `sonda mission` with the fake provider walks the
// fixture to `receipt` with a branch in a git worktree and a green net. This
// test drives the same path through the board on the dedicated green server
// (see playwright.config.ts), approves at the gate, and asserts the receipt,
// the branch and the worktree: the receipt through the path the board shows,
// the branch through the receipt it points at, and the worktree through the
// editor link S9 defines.
test.describe("a mission that ends with a receipt", () => {
  test.use({ baseURL: GREEN_BASE_URL });

  test("a mission on the fixture ends with a branch in a worktree, a green net and a receipt", async ({
    page,
  }) => {
    // The start runs the whole walk inside one POST, on a runner whose cache is
    // cold, so the default per-test limit is raised above the gate wait: a slow
    // machine must not look like a broken product.
    test.setTimeout(240_000);
    await page.goto("/");
    await expect(page.getByTestId("radar-node").first()).toBeVisible();
    await expect(page.getByTestId("mission-board")).toBeVisible();

    // A run-unique token keeps the mission branch `sonda/<slug>` free: a branch
    // a previous run left behind (or the T9 probe) must never collide.
    const token = Date.now().toString(36);
    const branch = `sonda/e2e-green-mission-${token}`;
    await page.getByTestId("mission-intent").fill(`e2e green mission ${token}`);
    await page.getByTestId("mission-start").click();

    // The engine walks the whole start synchronously inside the POST, running
    // the allowlisted suite inside a fresh worktree: one generous wait instead
    // of retries.
    const approve = page.getByTestId("mission-approve");
    // One locator only: the stop-reason element always exists, so `or` would
    // resolve two nodes and trip strict mode. Poll the property we care about,
    // and when the gate never opens fail with what the board recorded.
    try {
      await expect
        .poll(async () => await approve.isDisabled(), { timeout: 180_000 })
        .toBe(false);
    } catch (waitFailure) {
      const recorded: string[] = [];
      for (const id of ["mission-stop-reason", "mission-error", "mission-receipt"]) {
        const text = await page
          .getByTestId(id)
          .innerText()
          .catch(() => "");
        recorded.push(`${id}=${JSON.stringify(text.trim())}`);
      }
      // The board does not print a step's detail, but the record on disk has
      // it: reading it turns "the mission stopped" into "this command failed".
      const href = await page
        .getByTestId("mission-open-editor")
        .getAttribute("href")
        .catch(() => null);
      const worktree = href?.replace("vscode://file/", "");
      let steps = "";
      if (worktree) {
        const recordPath = path.join(path.dirname(decodeURIComponent(worktree)), "mission.json");
        if (existsSync(recordPath)) {
          const parsed: unknown = JSON.parse(readFileSync(recordPath, "utf-8"));
          const record = parsed as {
            mission?: { steps?: { name: string; state: string; detail: string }[] };
          };
          steps = (record.mission?.steps ?? [])
            .map((step) => `${step.name}=${step.state}: ${step.detail}`)
            .join(" | ");
        }
      }
      throw new Error(
        `the mission never reached the gate: ${recorded.join(" ")} steps=${steps} after ${String(waitFailure)}`,
      );
    }
    await expect(stepLocator(page, "locating")).toHaveAttribute("data-state", "passed");
    await expect(stepLocator(page, "impact")).toHaveAttribute("data-state", "passed");
    await expect(stepLocator(page, "net")).toHaveAttribute("data-state", "passed");
    await expect(stepLocator(page, "proposal")).toHaveAttribute("data-state", "waiting_approval");

    // The approval walks the proposal, the behaviour diff and the receipt
    // synchronously, so the same generous wait applies to its response.
    await approve.click();
    const receipt = page.getByTestId("mission-receipt");
    await expect(receipt).toBeVisible({ timeout: 180_000 });
    // Every step is passed, the receipt step included: a step-finish event
    // carries the state the mission entered, so the board closes the stream
    // only when the receipt step itself finishes.
    for (const name of [
      "locating",
      "impact",
      "net",
      "proposal",
      "behavior_diff",
      "receipt",
    ] as const) {
      await expect(stepLocator(page, name)).toHaveAttribute("data-state", "passed");
    }

    // The worktree: the board never prints it, but the editor link (S9) is the
    // vscode:// URI of the worktree path, so the link is the board's answer.
    const href = await page.getByTestId("mission-open-editor").getAttribute("href");
    expect(href).toMatch(/^vscode:\/\/file\//);
    const worktreePath = decodeURIComponent((href ?? "").replace("vscode://file/", ""));
    const missionId = worktreePath.match(/\/\.sonda\/missions\/([0-9a-f]{32})\/worktree$/);
    expect(missionId).not.toBeNull();
    expect(existsSync(worktreePath)).toBe(true);
    expect((worktreePath.match(/\.sonda\/missions\//g) ?? []).length).toBe(1);
    // The change lives in the worktree, not in the main tree (I-4).
    expect(readFileSync(path.join(worktreePath, "README.md"), "utf8")).toContain(
      "Refreshed by an accepted mission.",
    );
    greenMission = {
      worktree: worktreePath,
      branch,
      recordDir: path.dirname(worktreePath),
    };

    // The branch: the board shows the receipt path, and the receipt records
    // the branch and the worktree it was accepted on.
    const receiptLine = (await receipt.textContent()) ?? "";
    const receiptPath = receiptLine.split(": ").slice(1).join(": ");
    expect(existsSync(receiptPath)).toBe(true);
    const receiptText = readFileSync(receiptPath, "utf8");
    expect(receiptText).toContain(`Branch: ${branch}`);
    expect(receiptText).toContain(`Worktree: ${worktreePath.replaceAll("/", "\\")}`);
  });

  test.afterEach(() => {
    // The engine keeps the worktree and the branch of an accepted mission on
    // purpose; this test removes them so the fixture is left as it was found.
    const mission = greenMission;
    greenMission = null;
    if (mission === null) {
      return;
    }
    try {
      execFileSync("git", ["worktree", "remove", "--force", mission.worktree], {
        cwd: FIXTURE_REPO,
        stdio: "pipe",
      });
    } catch (error) {
      throw new Error(`could not remove the mission worktree ${mission.worktree}: ${String(error)}`);
    }
    try {
      execFileSync("git", ["branch", "-D", mission.branch], { cwd: FIXTURE_REPO, stdio: "pipe" });
    } catch (error) {
      throw new Error(`could not delete the mission branch ${mission.branch}: ${String(error)}`);
    }
    if (mission.recordDir !== "") {
      rmSync(mission.recordDir, { force: true, recursive: true });
    }
  });
});
