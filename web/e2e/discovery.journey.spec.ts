import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const DOMAIN = "disc_dom";
const SOURCE = "disc_site";
const START = "https://cdn.example.com/en/docs/acc/v1/getting-started.html";
// The fixture page links to this folder, which sits inside the default bounds of START.
const SUGGESTED = "https://cdn.example.com/en/docs/acc/v1/overview/";

test.describe.configure({ mode: "serial" });

test.describe("page discovery: turn it on, scan, review", () => {
  test.beforeAll(async ({ request }) => {
    await request.post("/api/registry/domains", {
      data: { id: DOMAIN, display_name: "Discovery domain", vault_folder: "Discovery domain" },
    });
    const created = await request.post(`/api/registry/domains/${DOMAIN}/sources`, {
      data: {
        id: SOURCE,
        display_name: "Docs site",
        adapter: "url_list",
        vault_subfolder: "Docs site",
        allowed_hosts: ["cdn.example.com"],
        enabled: true,
      },
    });
    expect([201, 409]).toContain(created.status());
    if (created.status() === 201) {
      const target = await request.post(`/api/registry/sources/${SOURCE}/targets`, {
        data: { role: "page", url: START },
      });
      expect(target.status()).toBe(201);
      expect((await request.post(`/api/registry/sources/${SOURCE}/sync`)).status()).toBe(202);
    }
    await expect
      .poll(
        async () => {
          const r = await request.get(`/api/registry/runs?source_id=${SOURCE}`);
          return (await r.json())[0]?.status;
        },
        { timeout: 60_000 },
      )
      .toBe("success");
  });

  test.afterAll(async ({ request }) => {
    await request.put("/api/config", { data: { feature_discovery: false } });
  });

  test("the card is hidden until the app-wide switch is on", async ({ page }) => {
    await page.goto(`/d/${DOMAIN}`);
    await expect(page.getByRole("heading", { name: "Discovery domain" })).toBeVisible();
    await expect(page.getByText("Page discovery")).toHaveCount(0);
  });

  test("the app-wide switch is set in Settings with the keyboard", async ({ page }) => {
    await page.goto("/settings#features");
    const flag = page.getByRole("switch", { name: "Page discovery" });
    await flag.focus();
    await page.keyboard.press("Space");
    await expect(flag).toBeChecked();
    await page.getByRole("button", { name: /^Save/ }).first().click();
    await expect
      .poll(async () => (await (await page.request.get("/api/system/features")).json()).discovery)
      .toBe(true);
  });

  test("turn discovery on for the domain, scan, and add the suggested page", async ({ page, request }) => {
    await page.goto(`/d/${DOMAIN}`);
    const toggle = page.getByRole("switch", { name: "Page discovery for this domain" });
    await expect(toggle).not.toBeChecked();
    await expect(page.getByRole("button", { name: "Scan now" })).toBeDisabled();
    await toggle.click();
    await expect(toggle).toBeChecked();

    await page.getByText("Bounds", { exact: true }).click();
    await expect(page.getByText("cdn.example.com/en/docs/acc/v1/")).toBeVisible();

    await page.getByRole("button", { name: "Scan now" }).click();
    await expect(page.getByText("1 new page(s) suggested")).toBeVisible();
    const row = page.getByRole("row", { name: new RegExp(`Select ${SUGGESTED} `) });
    await expect(row).toContainText("overview");
    await expect(row).toContainText("1 page");

    const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
    expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);

    await row.getByRole("button", { name: `Add ${SUGGESTED}` }).click();
    await expect(page.getByText("1 page(s) added")).toBeVisible();
    await expect(page.getByText("No suggestions waiting.")).toBeVisible();
    const targets = await (await request.get(`/api/registry/sources/${SOURCE}/targets`)).json();
    expect(targets.map((t: { url: string }) => t.url)).toContain(SUGGESTED);
  });

  test("bad bounds are refused before they are sent", async ({ page }) => {
    await page.goto(`/d/${DOMAIN}`);
    await page.getByText("Bounds", { exact: true }).click();
    await page.getByLabel("Never these folders").fill("archive");
    await page.getByRole("button", { name: "Save bounds" }).click();
    await expect(page.getByText("Each folder must start with / and contain no spaces.")).toBeVisible();
    await page.getByLabel("Never these folders").fill("/en/docs/acc/v1/archive/");
    await page.getByRole("button", { name: "Save bounds" }).click();
    await expect(page.getByText("Bounds saved")).toBeVisible();
  });
});
