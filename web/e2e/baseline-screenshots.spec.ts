import { test, expect } from "@playwright/test";

const routes = [
  "/",
  "/vault",
  "/graph",
  "/settings",
  "/changes",
  "/sources",
];

const viewports = [
  { width: 1280, height: 800 },
  { width: 1440, height: 900 },
];

for (const { width, height } of viewports) {
  test.describe(`baseline ${width}x${height}`, () => {
    test.use({ viewport: { width, height } });

    for (const path of routes) {
      test(`screenshot ${path}`, async ({ page }) => {
        await page.goto(path);
        await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
        await page.screenshot({
          path: `e2e/screenshots/${width}${path === "/" ? "-home" : path.replace(/\//g, "-")}.png`,
          fullPage: true,
        });
      });
    }
  });
}
