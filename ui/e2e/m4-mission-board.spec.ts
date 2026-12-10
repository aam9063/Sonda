// M4 acceptance (BRIEF.md, section 10, odd/tasks/m4-missions.md T9): a mission
// with a red net stops before the approval gate, showing the red_net reason and
// no approve action. The command bar is covered because it is the palette that
// seeds missions and switches views (S9).
//
// S2 also asks for a mission that ends with a branch in a worktree, a green net
// and a receipt on the fixture. The fixture side of that line is fixed and
// observed (odd/tasks/m4-missions.md T9): the generated suite collects and
// passes under a bare interpreter, and the engine recorded that run with
// exit 0 in the fixture's ledger; the derived Angular command exits 0 through
// the stub the fixture ships in web/node_modules/.bin/ng, and pnpm no longer
// installs dependencies before running it because the fixture pins
// verifyDepsBeforeRun: false.
//
// What still blocks the green mission on this machine is the engine, not the
// fixture: Sandbox._execute runs subprocess.run with argv[0] "pnpm", and
// Windows CreateProcess resolves only "pnpm" or "pnpm.exe", never the
// "pnpm.CMD" shim on PATH. Observed through the real engine: the net step ran
// pytest (exit 0 in the ledger) and then stopped with "could not run pnpm:
// [WinError 2]". The minimal engine fix is resolving the command with
// shutil.which in src/sonda/sandbox/, which this spec must not make; on a
// POSIX machine the mission should now reach the gate unchanged.
import { expect, test, type Page } from "@playwright/test";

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

// S2, acceptance line 1. Blocked by the engine on this machine (the sandbox
// cannot launch the Windows ".cmd" pnpm shim, see the comment at the top of
// this file), not by the fixture. The mission needs its own scripted provider,
// so the test will start a second `sonda open` on port 7878 with fake replies
// scripting a passing characterisation test and a benign proposal, start the
// mission through this board, approve at the gate, and assert the receipt, the
// branch and the worktree as S2 asks.
test.fixme("a mission on the fixture ends with a branch, a green net and a receipt", () => {
  // Needs the sandbox command resolution in src/sonda/sandbox/ (shutil.which
  // or a POSIX host): see odd/tasks/m4-missions.md T9.
});
