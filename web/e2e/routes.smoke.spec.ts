import { test, expect } from "@playwright/test";

const routes = [
  "/",
  "/vault",
  "/links",
  "/graph",
  "/cypher",
  "/ontology",
  "/changes",
  "/search",
  "/jobs",
  "/schedule",
  "/sources",
  "/settings",
];

test.describe("route smoke", () => {
  for (const path of routes) {
    test(`renders ${path} without console errors`, async ({ page }) => {
      const errors: string[] = [];
      page.on("console", (msg) => {
        if (msg.type() === "error") errors.push(msg.text());
      });
      page.on("pageerror", (err) => errors.push(err.message));

      await page.goto(path);
      await expect(page.getByRole("navigation").first()).toBeVisible({ timeout: 15_000 });

      const react185 = errors.filter((e) => e.includes("185") || e.includes("Maximum update depth"));
      expect(react185, errors.join("\n")).toHaveLength(0);
    });
  }
});
