import AxeBuilder from "@axe-core/playwright";
import { expect, test, type APIRequestContext } from "@playwright/test";

const SOURCE = "e2e_v1";

async function seedSource(request: APIRequestContext): Promise<void> {
  const config = {
    toc_base_url: "https://cdn.example.com/toc",
    page_base_url: "https://cdn.example.com/pages",
    portal_base_url: "https://aps.example.com/en/docs",
  };
  const created = await request.post("/api/registry/domains/aps/sources", {
    data: {
      id: SOURCE,
      display_name: "E2E fixture API",
      adapter: "aps_toc",
      vault_subfolder: "E2E fixture API",
      adapter_config: config,
      allowed_hosts: ["cdn.example.com", "aps.example.com"],
    },
  });
  expect([201, 409]).toContain(created.status());
  if (created.status() === 201) {
    const target = await request.post(`/api/registry/sources/${SOURCE}/targets`, {
      data: { role: "toc", url: `${config.toc_base_url}/${SOURCE}.json` },
    });
    expect(target.status()).toBe(201);
  }
}

test.describe("domains and sources", () => {
  test.beforeEach(async ({ request }) => {
    await seedSource(request);
  });

  test("a domain lists its sources with a status word and opens one", async ({ page }) => {
    // v6 IA: /domains redirects to Sources, which has no domain list; open the domain directly.
    await page.goto("/d/aps");
    await expect(page.getByRole("heading", { name: "Autodesk Platform Services" })).toBeVisible();
    const row = page.getByRole("row", { name: /E2E fixture API/ });
    await expect(row).toContainText(/Healthy|Warnings|Failing|Not synced yet|Disabled/);
    await row.getByRole("link", { name: "E2E fixture API" }).click();
    await expect(page).toHaveURL(new RegExp(`/d/aps/s/${SOURCE}$`));
    await expect(page.getByRole("navigation", { name: /breadcrumb/i })).toContainText("Domains");
    await expect(page.getByRole("navigation", { name: /breadcrumb/i })).toContainText(
      "E2E fixture API",
    );
  });

  test("deep links survive a refresh on the Runs and Settings tabs", async ({ page }) => {
    for (const tab of ["runs", "settings"]) {
      await page.goto(`/d/aps/s/${SOURCE}/${tab}`);
      await page.reload();
      await expect(page.getByRole("tab", { selected: true })).toHaveText(
        tab === "runs" ? "Runs" : "Settings",
      );
    }
  });

  test("a schedule can be set and saved with the keyboard alone", async ({ page }) => {
    await page.goto(`/d/aps/s/${SOURCE}/settings`);
    await page.getByRole("radio", { name: "Every N minutes" }).focus();
    await page.keyboard.press("Space");
    const minutes = page.getByLabel("Minutes between runs");
    await minutes.fill("5");
    await expect(page.getByText(/at most every 15 minutes/i)).toBeVisible();
    await minutes.fill("30");
    await expect(page.getByText("Next runs")).toBeVisible();
    await page.getByRole("button", { name: "Save" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Settings updated.")).toBeVisible();
    await page.reload();
    await expect(page.getByRole("radio", { name: "Every N minutes" })).toBeChecked();
  });

  for (const path of ["/domains", "/d/aps", `/d/aps/s/${SOURCE}`, `/d/aps/s/${SOURCE}/settings`]) {
    test(`axe clean on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
      // A redirect shows the lazy-page placeholder first; wait for the page itself.
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 15_000 });
      const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});
