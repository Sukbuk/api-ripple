import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/**
 * v6 P1 gate (U1): every primary destination is at most two steps from Today.
 * Covers mouse and keyboard paths; axe on Today, Library, Sources.
 */

const PRIMARY: { group: string; item: string; path: string | RegExp }[] = [
  { group: "Library", item: "Notes", path: /\/library/ },
  { group: "Sources", item: "Sources", path: /\/sources/ },
  { group: "Explore", item: "Links", path: /\/explore\/links/ },
  { group: "Settings", item: "Settings", path: /\/settings/ },
];

async function clickNav(page: import("@playwright/test").Page, group: string, item: string) {
  const groupBtn = page.getByRole("button", { name: group, exact: true });
  await expect(groupBtn).toBeVisible();
  const itemBtn = page.getByRole("button", { name: item, exact: true });
  if (await itemBtn.isVisible()) {
    await itemBtn.click();
    return;
  }
  await groupBtn.click();
  await expect(itemBtn).toBeVisible();
  await itemBtn.click();
}

test.describe("P1 navigation gate", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  });

  for (const dest of PRIMARY) {
    test(`mouse: Today → ${dest.item} in ≤2 steps`, async ({ page }) => {
      await page.goto("/");
      await clickNav(page, dest.group, dest.item);
      await expect(page).toHaveURL(dest.path);
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
    });
  }

  test("keyboard: command palette reaches Library from Today", async ({ page }) => {
    await page.keyboard.press("Control+k");
    await page.getByPlaceholder(/Navigate, run actions/).fill("Notes");
    await page.getByRole("option", { name: "Notes" }).click();
    await expect(page).toHaveURL(/\/library/);
  });

  test("keyboard: command palette reaches Sources from Today", async ({ page }) => {
    await page.keyboard.press("Control+k");
    await page.getByPlaceholder(/Navigate, run actions/).fill("Sources");
    await page.getByRole("option", { name: "Sources", exact: true }).click();
    await expect(page).toHaveURL(/\/sources/);
  });

  for (const path of ["/", "/library", "/sources"]) {
    test(`axe clean on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 15_000 });
      await page.waitForLoadState("networkidle");
      const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});