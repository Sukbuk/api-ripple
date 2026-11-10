import AxeBuilder from "@axe-core/playwright";
import { expect, test, type APIRequestContext } from "@playwright/test";

async function seed(request: APIRequestContext): Promise<void> {
  await request.post("/api/registry/domains", {
    data: { id: "shell_dom", display_name: "Shell domain", vault_folder: "Shell domain" },
  });
  await request.post("/api/registry/domains/shell_dom/sources", {
    data: {
      id: "shell_src",
      display_name: "Shell fixture source",
      adapter: "aps_toc",
      vault_subfolder: "Shell fixture source",
      adapter_config: {
        toc_base_url: "https://cdn.example.com/toc",
        page_base_url: "https://cdn.example.com/pages",
        portal_base_url: "https://aps.example.com/en/docs",
      },
      allowed_hosts: ["cdn.example.com", "aps.example.com"],
    },
  });
}

test.describe("shell", () => {
  test.beforeEach(async ({ request }) => {
    await seed(request);
  });

  test("the old explore paths redirect and keep their query string", async ({ page }) => {
    await page.goto("/graph?focus=abc");
    await expect(page).toHaveURL(/\/explore\/graph\?focus=abc$/);
    await page.goto("/search");
    await expect(page).toHaveURL(/\/explore\/search$/);
  });

  test("the primary nav lists top-level groups and Explore sub-routes", async ({ page }) => {
    await page.goto("/");
    // One-item groups are a single nav button; multi-item groups have a toggle with the group name.
    for (const label of ["Today", "Library", "Sources", "Explore", "Settings"]) {
      await expect(page.getByRole("button", { name: label, exact: true })).toBeVisible();
    }
    for (const label of ["Links", "Search", "Graph"]) {
      await expect(page.getByRole("button", { name: label, exact: true })).toBeVisible();
    }
  });

  test("the domain panel lists sources, switches domains and hides with [", async ({ page }) => {
    await page.goto("/d/shell_dom");
    const panel = page.getByRole("complementary", { name: "Domains and sources" });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("option", { name: /Shell fixture source/ })).toBeVisible();
    await panel.getByLabel("Filter sources").fill("nothing like this");
    await expect(panel.getByText("No sources match.")).toBeVisible();
    await panel.getByLabel("Filter sources").fill("");
    await panel.getByRole("option", { name: /Shell fixture source/ }).click();
    await expect(page).toHaveURL(/\/d\/shell_dom\/s\/shell_src$/);
    await expect(panel.getByRole("option", { name: /Shell fixture source/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    await page.locator("#main").click();
    await page.keyboard.press("[");
    await expect(panel).toHaveCount(0);
    await page.keyboard.press("[");
    await expect(page.getByRole("complementary", { name: "Domains and sources" })).toBeVisible();
  });

  test("the palette searches inside the current domain unless told otherwise", async ({ page }) => {
    await page.goto("/d/shell_dom");
    await expect(page.getByRole("complementary", { name: "Domains and sources" })).toBeVisible();
    await page.keyboard.press("Control+k");
    await page.getByPlaceholder(/Navigate, run actions/).fill("fixture");
    await expect(page.getByText("Searching in shell_dom")).toBeVisible();
    await expect(page.getByRole("option", { name: "Shell fixture source" })).toBeVisible();
    await page.getByRole("button", { name: "All domains" }).click();
    await expect(page.getByText("Searching all domains")).toBeVisible();
    await page.getByRole("option", { name: "Shell fixture source" }).click();
    await expect(page).toHaveURL(/\/d\/shell_dom\/s\/shell_src$/);
  });

  test("the Sources entry carries a text badge when a source needs attention", async ({
    page,
    request,
  }) => {
    const overview = await (await request.get("/api/registry/overview")).json();
    await page.goto("/");
    const entry = page.getByRole("button", { name: "Sources", exact: true });
    await expect(entry).toBeVisible();
    if (overview.needs_attention.length > 0) {
      await expect(page.getByLabel(/need attention/)).toBeVisible();
    }
  });

  for (const path of ["/", "/d/shell_dom", "/explore/search"]) {
    test(`axe clean with the new shell on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
      // A redirect shows the lazy-page placeholder first; wait for the page itself.
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 15_000 });
      await page.waitForLoadState("networkidle");
      const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});

test("axe stays clean while a notification is unread", async ({ page }) => {
  await page.goto("/domains/new");
  await page.getByLabel("Name", { exact: true }).fill("Notify me");
  await page.getByRole("button", { name: "Create domain" }).click();
  await expect(page).toHaveURL(/\/d\/notify_me$/);
  await expect(page.getByRole("button", { name: /1 unread notifications/ })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
});
