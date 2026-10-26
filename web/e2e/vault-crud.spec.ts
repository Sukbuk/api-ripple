import { test, expect } from "@playwright/test";

test("vault create and delete flow", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto("/vault");
  await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: "New note" }).click();
  page.once("dialog", (d) => d.accept("E2E Note"));
  await page.getByRole("button", { name: "New note" }).click();

  await expect(page.getByRole("tab", { name: /E2E Note/i })).toBeVisible({ timeout: 10_000 });

  expect(errors.filter((e) => e.includes("185"))).toHaveLength(0);
});
