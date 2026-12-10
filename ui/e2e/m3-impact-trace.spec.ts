// M3 acceptance (BRIEF.md, section 10): the impact of a node lists its known
// dependents and the tests that cover them, the flight trace of a route reaches
// persistence, and injection hops come out inferred and drawn discontinuous.
import { expect, test, type Page } from "@playwright/test";

const ENTRY_NODE_ID = "app/api/users.py";
const PERSISTENCE_DEPENDENCY = "app/repositories/user_repository.py";
const DIRECT_DEPENDENT = "app/services/user_service.py";
const COVERING_TEST = "tests/test_users.py";

function node(page: Page, id: string) {
  return page.locator(`[data-node-id="${id}"]`);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("radar-node").first()).toBeVisible();
});

test("the impact wave lists dependents and covering tests", async ({ page }) => {
  await node(page, PERSISTENCE_DEPENDENCY).click();

  await page.getByTestId("view-impact").click();

  await expect(page.getByTestId("impact-wave")).toBeVisible();
  const rows = page.getByTestId("impact-row");
  await expect(rows.first()).toBeVisible();
  await expect(page.getByText(DIRECT_DEPENDENT, { exact: false }).first()).toBeVisible();
  await expect(page.getByText(COVERING_TEST, { exact: false }).first()).toBeVisible();
});

test("the flight trace reaches persistence and marks the injection hop", async ({ page }) => {
  await node(page, ENTRY_NODE_ID).click();

  await page.getByTestId("view-trace").click();

  await expect(page.getByTestId("flight-trace")).toBeVisible();
  await expect(page.getByTestId("trace-reaches")).toBeVisible();
  const inferred = page.getByTestId("trace-hop-inferred").first();
  await expect(inferred).toBeVisible();
  await expect(inferred).toHaveAttribute("data-confidence", "inferred");
});

test("the I and T keys open the two M3 views", async ({ page }) => {
  await node(page, ENTRY_NODE_ID).click();

  await page.keyboard.press("i");
  await expect(page.getByTestId("impact-wave")).toBeVisible();

  await page.keyboard.press("t");
  await expect(page.getByTestId("flight-trace")).toBeVisible();
  await expect(page.getByTestId("trace-reaches")).toBeVisible();
});
