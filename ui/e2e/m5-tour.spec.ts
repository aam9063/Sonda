// M5 acceptance (S4): the header button and Shift+T open the first-day tour,
// the overlay walks the five stops in the backend's order, and Escape and the
// close control dismiss it.
import { expect, test, type Page } from "@playwright/test";

const STOP_IDS = ["entry-points", "state", "tests", "maintainer", "hottest"] as const;
const STOP_TITLES = [
  "Entry points",
  "Where state lives",
  "How tests run",
  "Who maintains it",
  "The hottest zone",
] as const;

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

async function openTourFromHeader(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByTestId("tour-open").click();
  await expect(page.getByTestId("tour")).toBeVisible();
  await expect(page.getByTestId("tour-stop-entry-points")).toBeVisible();
}

test("the header button opens the tour and walks the five stops in order", async ({ page }) => {
  await openTourFromHeader(page);

  for (const [index, id] of STOP_IDS.entries()) {
    const stop = page.getByTestId(`tour-stop-${id}`);
    await expect(stop).toBeVisible();
    await expect(stop).toContainText(STOP_TITLES[index] ?? "");
    const next = page.getByTestId("tour-next");
    if (index < STOP_IDS.length - 1) {
      await expect(next).toBeEnabled();
      await next.click();
    }
  }
  await expect(page.getByTestId("tour-next")).toBeDisabled();
});

test("previous returns to the earlier stop", async ({ page }) => {
  await openTourFromHeader(page);

  await page.getByTestId("tour-next").click();
  await expect(page.getByTestId("tour-stop-state")).toBeVisible();
  await expect(page.getByTestId("tour-prev")).toBeEnabled();
  await page.getByTestId("tour-prev").click();
  await expect(page.getByTestId("tour-stop-entry-points")).toBeVisible();
});

test("Shift+T opens the tour and Escape closes it", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("tour-open")).toBeVisible();
  await page.keyboard.press("Shift+T");
  await expect(page.getByTestId("tour")).toBeVisible();
  await expect(page.getByTestId("tour-stop-entry-points")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.getByTestId("tour")).toHaveCount(0);
});

test("the close control dismisses the tour", async ({ page }) => {
  await openTourFromHeader(page);

  await page.getByTestId("tour-close").click();
  await expect(page.getByTestId("tour")).toHaveCount(0);
});
