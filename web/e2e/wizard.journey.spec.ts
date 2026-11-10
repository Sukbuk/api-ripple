import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const TOC = "https://cdn.example.com/toc/partner_auth_v1.json";

test.describe.configure({ mode: "serial" });

test.describe("add a domain, add a source, check it, enable it and sync", () => {
  test("add a domain", async ({ page }) => {
    await page.goto("/domains/new");
    await page.getByLabel("Name", { exact: true }).fill("Partner APIs");
    await expect(page.getByLabel("ID", { exact: true })).toHaveValue("partner_apis");
    await expect(page.getByLabel("Vault folder")).toHaveValue("Partner APIs");
    await page.getByRole("button", { name: "Create domain" }).click();
    await expect(page).toHaveURL(/\/d\/partner_apis$/);
  });

  test("the wizard will not pass the check until every host is allowed", async ({ page }) => {
    await page.goto("/d/partner_apis/sources/new");
    await page.getByRole("radio", { name: /Autodesk documentation/ }).check();
    await page.getByRole("button", { name: "Next" }).click();

    await page.getByLabel("Name", { exact: true }).fill("Partner Auth");
    await expect(page.getByLabel("ID", { exact: true })).toHaveValue("partner_auth");
    await page.getByLabel("ID", { exact: true }).fill("partner_auth_v1");
    await page.getByLabel("Contents URL").fill(TOC);
    await page.getByLabel("Page base URL").fill("https://cdn.example.com/pages");
    await page.getByLabel("Portal base URL").fill("https://aps.example.com/en/docs");
    await page.getByRole("button", { name: "Next" }).click();

    await expect(page.getByRole("heading", { name: "Check" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Check targets" })).toBeDisabled();
    await expect(page.getByText(/Allow aps.example.com, cdn.example.com/)).toBeVisible();

    await page.getByRole("checkbox", { name: "Allow cdn.example.com" }).check();
    await page.getByRole("checkbox", { name: "Allow aps.example.com" }).check();
    await page.getByRole("button", { name: "Check targets" }).click();
    await expect(page.getByText(/Found 3 document/)).toBeVisible();
    await expect(page.getByText("Getting Started")).toBeVisible();

    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByRole("heading", { name: "Schedule" })).toBeVisible();
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByRole("heading", { name: "Review" })).toBeVisible();
    await page.getByRole("switch", { name: "Enable now" }).click();
    await page.getByRole("button", { name: "Create source" }).click();
    await expect(page).toHaveURL(/\/d\/partner_apis\/s\/partner_auth_v1$/);
  });

  test("an edit after the check invalidates it", async ({ page }) => {
    await page.goto("/d/partner_apis/sources/new");
    await page.getByRole("radio", { name: /Autodesk documentation/ }).check();
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByLabel("Name", { exact: true }).fill("Another");
    await page.getByLabel("Contents URL").fill("https://cdn.example.com/toc/another.json");
    await page.getByLabel("Page base URL").fill("https://cdn.example.com/pages");
    await page.getByLabel("Portal base URL").fill("https://cdn.example.com/docs");
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("checkbox", { name: "Allow cdn.example.com" }).check();
    await page.getByRole("button", { name: "Check targets" }).click();
    await expect(page.getByText(/Found 3 document/)).toBeVisible();
    await page.getByRole("checkbox", { name: "Allow cdn.example.com" }).uncheck();
    await expect(page.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  test("sync the new source and read its documents", async ({ page, request }) => {
    await page.goto("/d/partner_apis/s/partner_auth_v1");
    const run = page.locator("#main").getByRole("button", { name: "Run sync" });
    await expect(run).toBeEnabled();
    await run.click();
    await expect
      .poll(
        async () => {
          const r = await request.get("/api/registry/sources/partner_auth_v1/documents");
          return (await r.json()).total;
        },
        { timeout: 60_000 },
      )
      .toBe(3);
    // Documents are stored before the run is closed; wait for the run itself to finish.
    await expect
      .poll(
        async () => {
          const r = await request.get("/api/registry/runs?source_id=partner_auth_v1");
          return (await r.json())[0]?.status;
        },
        { timeout: 60_000 },
      )
      .toBe("success");
    await page.goto("/d/partner_apis/s/partner_auth_v1/documents");
    await expect(page.getByRole("cell", { name: "Getting Started" })).toBeVisible();
    await page.getByLabel("Search documents").fill("zzz-no-match");
    await expect(page.getByText(/No documents match these filters/)).toBeVisible();
    await page.goto("/d/partner_apis/s/partner_auth_v1/runs");
    await expect(page.getByRole("row", { name: /success/ })).toBeVisible();
    await page.getByRole("link", { name: /^#\d+$/ }).first().click();
    await expect(page.getByRole("heading", { name: /^Run #/ })).toBeVisible();
    await expect(page.getByText("Config snapshot (redacted)")).toBeVisible();
  });

  for (const path of [
    "/domains/new",
    "/d/partner_apis/sources/new",
    "/d/partner_apis/s/partner_auth_v1/documents",
    "/runs",
  ]) {
    test(`axe clean on ${path}`, async ({ page }) => {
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

test.describe("add an OpenAPI source", () => {
  test("check, create enabled, sync, and read one note per operation", async ({ page, request }) => {
    await request.post("/api/registry/domains", {
      data: { id: "spec_dom", display_name: "Spec domain", vault_folder: "Spec domain" },
    });
    await page.goto("/d/spec_dom/sources/new");
    await page.getByRole("radio", { name: /OpenAPI spec/ }).check();
    await page.getByRole("button", { name: "Next" }).click();

    await page.getByLabel("Name", { exact: true }).fill("Items API");
    await page.getByLabel("Spec URL").fill("https://api.example.com/openapi.yaml");
    await page.getByRole("button", { name: "Next" }).click();

    await expect(page.getByRole("button", { name: "Check targets" })).toBeDisabled();
    await page.getByRole("checkbox", { name: "Allow api.example.com" }).check();
    await page.getByRole("button", { name: "Check targets" }).click();
    await expect(page.getByText(/Found 3 document/)).toBeVisible();
    await expect(page.getByText("GET /items", { exact: true }).first()).toBeVisible();
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("switch", { name: "Enable now" }).click();
    await page.getByRole("button", { name: "Create source" }).click();
    await expect(page).toHaveURL(/\/d\/spec_dom\/s\/items_api$/);

    await page.locator("#main").getByRole("button", { name: "Run sync" }).click();
    await expect
      .poll(
        async () => {
          const r = await request.get("/api/registry/sources/items_api/documents");
          return (await r.json()).total;
        },
        { timeout: 60_000 },
      )
      .toBe(3);
    await page.goto("/d/spec_dom/s/items_api/documents");
    await expect(page.getByRole("cell", { name: "GET /items", exact: true })).toBeVisible();
  });

  test("the domain page offers the drift card only when both kinds of source exist", async ({
    page,
  }) => {
    await page.goto("/d/spec_dom");
    await expect(page.getByText("Docs and spec")).toHaveCount(0);
  });
});
