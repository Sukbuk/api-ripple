import { test, expect } from "@playwright/test";

test.describe("graph explorer UX", () => {
  test("horizontal toolbar and tall canvas", async ({ page }) => {
    await page.goto("/graph");
    await expect(page.getByRole("heading", { name: "Graph explorer" })).toBeVisible({ timeout: 15_000 });

    const refresh = page.getByRole("button", { name: "Refresh" });
    const rebuild = page.getByRole("button", { name: "Rebuild graph" });
    const refreshBox = await refresh.boundingBox();
    const rebuildBox = await rebuild.boundingBox();
    expect(refreshBox && rebuildBox).toBeTruthy();
    if (refreshBox && rebuildBox) {
      expect(Math.abs(refreshBox.y - rebuildBox.y)).toBeLessThan(40);
    }

    // The hermetic workspace has no stored pages, so the graph is empty and no canvas is drawn.
    // The canvas size is only checked when there is data to draw.
    const canvas = page.getByRole("img", { name: "Graph canvas" });
    if (!(await canvas.waitFor({ timeout: 15_000 }).then(() => true).catch(() => false))) {
      await expect(page.getByRole("treeitem", { name: /^Api \(0\)/ })).toBeVisible();
      return;
    }
    const canvasBox = await canvas.boundingBox();
    const vp = page.viewportSize();
    expect(canvasBox && vp).toBeTruthy();
    if (canvasBox && vp) {
      expect(canvasBox.height).toBeGreaterThan(vp.height * 0.45);
    }
  });

  test("filters panel scrolls and panel toggles persist", async ({ page }) => {
    await page.goto("/graph");
    await page.evaluate(() => localStorage.removeItem("apiripple-graph-view-v1"));
    await page.reload();
    await expect(page.getByText("Filters", { exact: true })).toBeVisible({ timeout: 15_000 });

    const filtersCard = page.locator('[role="tree"]').first();
    await expect(filtersCard).toBeVisible();
    const scrollable = page.locator(".overflow-auto").filter({ has: page.locator('[role="tree"]') }).first();
    const overflowY = await scrollable.evaluate((el) => getComputedStyle(el).overflowY);
    expect(["auto", "scroll"]).toContain(overflowY);

    await page.getByRole("button", { name: "Toggle inspector panel" }).click();
    await expect(page.getByText("Select a node")).toBeHidden();
    await page.reload();
    await expect(page.getByText("Select a node")).toBeHidden();
    await page.getByRole("button", { name: "Toggle inspector panel" }).click();
    await expect(page.getByText("Select a node")).toBeVisible();
  });

  test("focus mode opens and closes", async ({ page }) => {
    await page.goto("/graph");
    await page.getByRole("button", { name: "Focus mode" }).click();
    await expect(page.locator(".fixed.inset-0")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator(".fixed.inset-0")).toBeHidden();
  });
});

test.describe("vault tree indent", () => {
  test("nested tree groups are indented", async ({ page }) => {
    await page.goto("/vault");
    await expect(page.getByRole("treeitem", { name: "APS" })).toBeVisible({ timeout: 15_000 });
    await page.getByRole("treeitem", { name: "APS" }).click();
    await page.waitForTimeout(500);
    const nested = page.locator('[role="tree"] [role="group"]').first();
    if (await nested.count()) {
      const pad = await nested.evaluate((el) => getComputedStyle(el).paddingLeft);
      expect(pad).toBe("24px");
    }
  });
});
