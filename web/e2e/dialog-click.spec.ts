import { test, expect } from "@playwright/test";

test("Add from URL dialog accepts mouse clicks on the input", async ({ page }) => {
  await page.goto("/sources");
  await page.getByRole("button", { name: "Add from URL" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const input = dialog.getByPlaceholder(/aps\.autodesk\.com/);
  await input.click({ timeout: 10_000 });
  await input.fill("https://aps.autodesk.com/en/docs/acc/v1/");
  await expect(input).toHaveValue(/acc\/v1/);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
});
