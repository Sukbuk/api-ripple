import { expect, test } from "@playwright/test";

test.describe("today IA", () => {
  test("reaches Library, Sources, Explore, and Settings in one click from Today", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();

    await page.getByRole("button", { name: "Library", exact: true }).click();
    await expect(page).toHaveURL(/\/library/);

    await page.getByRole("button", { name: "Today", exact: true }).click();
    await expect(page).toHaveURL(/\/(\?tab=feed)?$/);

    await page.getByRole("button", { name: "Sources", exact: true }).click();
    await expect(page).toHaveURL(/\/sources$/);

    await page.getByRole("button", { name: "Today", exact: true }).click();

    await page.getByRole("button", { name: "Explore", exact: true }).click();
    await expect(page).toHaveURL(/\/explore\/links$/);

    await page.getByRole("button", { name: "Today", exact: true }).click();

    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await expect(page).toHaveURL(/\/settings$/);
  });

  test("legacy inbox and changes routes land on Today tabs", async ({ page }) => {
    await page.goto("/inbox");
    await expect(page).toHaveURL(/\?tab=feed/);
    await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();

    await page.goto("/changes");
    await expect(page).toHaveURL(/\?tab=history/);
    await expect(page.getByRole("tab", { name: "History" })).toHaveAttribute("data-state", "active");
  });

  test("/vault redirects to /library", async ({ page }) => {
    await page.goto("/vault");
    await expect(page).toHaveURL(/\/library\/?$/);
  });
});
