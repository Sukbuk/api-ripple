import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const routes = ["/", "/vault", "/changes", "/inbox", "/settings", "/sources", "/postman"];

test.describe("accessibility smoke", () => {
  for (const path of routes) {
    test(`axe clean on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
      // A redirect shows the lazy-page placeholder first; wait for the page itself.
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 15_000 });
      const results = await new AxeBuilder({ page })
        .disableRules(["color-contrast"])
        .analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});
