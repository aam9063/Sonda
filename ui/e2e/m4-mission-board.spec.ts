// M4 acceptance (BRIEF.md, section 10, odd/tasks/m4-missions.md T9): a mission
// with a red net stops before the approval gate, showing the red_net reason and
// no approve action. The command bar is covered because it is the palette that
// seeds missions and switches views (S9).
//
// S2 also asks for a mission that ends with a branch in a worktree, a green net
// and a receipt on the fixture. No scripting of SONDA_LLM_FAKE_REPLIES can
// reach that: the sandbox runs the derived allowlist (`pytest`, and also
// `pnpm -C web exec ng test` because web/package.json declares @angular deps)
// with the interpreter of the sonda server, and on the fixture
// - pytest fails collection: tests/test_users.py imports app.domain.user,
//   which needs email-validator, and the fixture's own dependencies are not
//   installed in that interpreter (observed through the real engine as
//   "pytest exited 2", even with a net test that fixes sys.path), and
// - the ng command exits nonzero on the fixture ("not available when running
//   the Angular CLI outside a workspace"), so the net can never be green even
//   with a passing pytest.
// Either failure stops the mission with red_net before the proposal (I-6), so
// the gate, the receipt and the behaviour diff are unreachable from ui/e2e
// alone: see the test.fixme below and odd/tasks/m4-missions.md T9.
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

// S2, acceptance line 1. Blocked by the engine and the fixture, not by this
// spec: see the comment at the top of this file.
test.fixme("a mission on the fixture ends with a branch, a green net and a receipt", () => {
  // Needs an engine or fixture change (the sandbox interpreter or the
  // allowlist), which this spec must not make: see odd/tasks/m4-missions.md T9.
});
