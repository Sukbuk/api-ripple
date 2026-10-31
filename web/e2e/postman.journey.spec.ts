import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// The API is mocked so the builder can be driven in a hermetic workspace that has no synced
// documentation. The API itself is covered by tests/test_a9_postman_api.py and the generator by
// tests/test_a9_postman.py.

const ROWS = [
  {
    page_id: "list-items",
    source_id: "dm_v1",
    api_title: "Data Management API",
    title: "GET list items",
    method: "GET",
    path: "https://developer.api.autodesk.com/data/v1/projects/{projectId}/items",
    auth_context: "user context required",
    scopes: ["data:read"],
  },
  {
    page_id: "create-item",
    source_id: "dm_v1",
    api_title: "Data Management API",
    title: "POST create item",
    method: "POST",
    path: "https://developer.api.autodesk.com/data/v1/projects/{projectId}/items",
    auth_context: "user context required",
    scopes: ["data:write"],
  },
  {
    page_id: "get-token",
    source_id: "auth_v2",
    api_title: "Authentication API",
    title: "POST token",
    method: "POST",
    path: "https://developer.api.autodesk.com/authentication/v2/token",
    auth_context: "No security required",
    scopes: [],
  },
];

type Spec = {
  name: string;
  items: { page_id: string }[];
  chain_ids: boolean;
  variables: { name: string; value: string; rename_to: string | null }[];
};

function previewFor(spec: Spec) {
  return {
    collection: {
      info: { name: spec.name },
      item: [
        {
          name: "Data Management API",
          item: spec.items.map((i) => ({
            name: ROWS.find((r) => r.page_id === i.page_id)?.title ?? i.page_id,
            request: { method: ROWS.find((r) => r.page_id === i.page_id)?.method ?? "GET" },
          })),
        },
      ],
    },
    environment: { name: `${spec.name} environment`, values: [] },
    warnings: ["The selection needs both user (3-legged) and app (2-legged) tokens"],
    missing: [],
    summary: {
      requests: spec.items.length,
      folders: 1,
      auth_mode: "3lo",
      scopes_2lo: [],
      scopes_3lo: ["data:read", "data:write"],
      chained: [{ request: "GET list items", variable: "projectId" }],
      variables: [
        { name: "base_url", value: "https://developer.api.autodesk.com", secret: false, description: "Server for the requests", used_by: spec.items.length, custom: false },
        { name: "client_id", value: "", secret: false, description: "Client ID of your APS app", used_by: 0, custom: false },
        { name: "client_secret", value: "", secret: true, description: "Client secret of your APS app", used_by: 0, custom: false },
        { name: "projectId", value: "", secret: false, description: "", used_by: spec.items.length, custom: false },
      ],
    },
  };
}

async function mockApi(page: Page): Promise<{ saved: Spec[]; previews: Spec[] }> {
  const seen = { saved: [] as Spec[], previews: [] as Spec[] };
  await page.route("**/api/sources", (r) => r.fulfill({ json: [{ id: "dm_v1", title: "Data Management" }] }));
  await page.route(
    (url) => url.pathname === "/api/postman/endpoints",
    (r) => {
      const method = new URL(r.request().url()).searchParams.get("method");
      const items = method ? ROWS.filter((row) => row.method === method) : ROWS;
      return r.fulfill({ json: { items, total: items.length, limit: 25, offset: 0 } });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/postman/preview",
    (r) => {
      const spec = (r.request().postDataJSON() as { spec: Spec }).spec;
      seen.previews.push(spec);
      return r.fulfill({ json: previewFor(spec) });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/postman/collections",
    async (r) => {
      if (r.request().method() === "POST") {
        const spec = r.request().postDataJSON() as Spec;
        seen.saved.push(spec);
        return r.fulfill({
          status: 201,
          json: {
            ...spec,
            id: 7,
            created_at: "2026-10-31T00:00:00Z",
            updated_at: "2026-10-31T00:00:00Z",
            last_exported_at: null,
            items: spec.items.map((i) => ({ ...i, folder: null, name: null, state: "ok" })),
            pages: Object.fromEntries(ROWS.map((row) => [row.page_id, row])),
          },
        });
      }
      return r.fulfill({ json: { items: [] } });
    },
  );
  return seen;
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
}

test.describe("postman collection builder", () => {
  test("an empty list invites the first collection and is axe clean", async ({ page }) => {
    await mockApi(page);
    await page.goto("/postman");
    await expect(page.getByRole("heading", { name: "Postman collections", level: 1 })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("No collections yet")).toBeVisible();
    await expectNoAxeViolations(page);
    await page.getByRole("button", { name: "New collection" }).first().click();
    await expect(page).toHaveURL(/\/postman\/new/);
  });

  test("picks, orders, names, renames a variable, reviews, saves and offers the downloads", async ({ page }) => {
    const seen = await mockApi(page);
    await page.goto("/postman/new");
    await expect(page.getByRole("heading", { name: "Endpoints", level: 2 })).toBeVisible({ timeout: 15_000 });

    // Nothing selected: the next step is refused with a reason.
    await expect(page.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
    await expect(page.getByText("Select at least one endpoint.")).toBeVisible();
    await expectNoAxeViolations(page);

    await page.getByRole("checkbox", { name: "Select POST create item" }).click();
    await page.getByRole("checkbox", { name: "Select GET list items" }).click();
    await expect(page.getByText("2 endpoints selected")).toBeVisible();
    const basket = page.getByRole("region", { name: "Selected endpoints" });
    await expect(basket.getByRole("listitem").first()).toContainText("POST create item");

    // Order matters: move the second one up.
    await basket.getByRole("button", { name: "Up GET list items" }).click();
    await expect(basket.getByRole("listitem").first()).toContainText("GET list items");

    // A filter lives in the URL.
    await page.getByRole("combobox", { name: "Method" }).click();
    await page.getByRole("option", { name: "GET" }).click();
    await expect(page).toHaveURL(/method=GET/);
    await expect(page.getByRole("checkbox", { name: "Select POST token" })).toHaveCount(0);

    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Settings", level: 2 })).toBeVisible();
    await expect(page).toHaveURL(/step=settings/);
    await expect(page.getByText("Name the collection.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Next", exact: true })).toBeDisabled();

    await page.getByLabel("Collection name").fill("Team items");
    await expect(page.getByRole("cell", { name: /base_url/ })).toBeVisible({ timeout: 10_000 });
    await expect(page.getByLabel("Value of client_secret")).toBeDisabled();
    await page.getByLabel("Rename projectId").fill("project");
    await page.getByRole("checkbox", { name: "Pass IDs between requests" }).click();
    await page.getByLabel("New variable name").fill("team");
    await page.getByLabel("Value", { exact: true }).fill("blue");
    await page.getByRole("button", { name: "Add variable" }).click();
    await expectNoAxeViolations(page);

    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Review and download", level: 2 })).toBeVisible();
    await expect(page.getByText(/2 requests in 1 folder/)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("Check these before you use it")).toBeVisible();
    await expect(page.getByText(/GET list items sets/)).toBeVisible();
    await expect(page.getByText("Folder: Data Management API")).toBeVisible();
    await expect(page.getByRole("link", { name: "Download .zip" })).toHaveCount(0);
    await expectNoAxeViolations(page);

    await page.getByRole("button", { name: "Save collection" }).click();
    await expect(page).toHaveURL(/\/postman\/7\?step=review/);
    expect(seen.saved).toHaveLength(1);
    const body = seen.saved[0]!;
    expect(body.name).toBe("Team items");
    expect(body.chain_ids).toBe(true);
    expect(body.items.map((i) => i.page_id)).toEqual(["list-items", "create-item"]);
    expect(body.variables).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ name: "projectId", rename_to: "project" }),
        expect.objectContaining({ name: "team", value: "blue" }),
      ]),
    );
    expect(JSON.stringify(body)).not.toContain("client_secret");

    const zip = page.getByRole("link", { name: "Download .zip" });
    await expect(zip).toHaveAttribute("href", "/api/postman/collections/7/export?part=zip");
    await expect(page.getByRole("link", { name: "Environment only" })).toHaveAttribute(
      "href",
      "/api/postman/collections/7/export?part=environment",
    );
  });

  test("a link cannot skip ahead to a step the draft has not earned", async ({ page }) => {
    await mockApi(page);
    await page.goto("/postman/new?step=review");
    await expect(page.getByRole("heading", { name: "Endpoints", level: 2 })).toBeVisible({ timeout: 15_000 });
  });
});
