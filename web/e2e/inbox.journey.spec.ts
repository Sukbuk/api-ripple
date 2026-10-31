import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// The API is mocked here so the populated Inbox and the migration banner can be driven in a
// hermetic workspace that has neither changes nor a legacy folder. The API side is covered by
// tests/test_a6_intel.py and tests/test_a1_workspace_migrate.py.

function item(id: number, risk: string, label: string, name: string) {
  return {
    id,
    run_id: 1,
    page_key: `k${id}`,
    page_id: null,
    change_type: "endpoint",
    display_name: name,
    portal_url: `https://docs.example.test/${id}`,
    source_id: "api",
    operation: "modified",
    technical_risk: risk,
    risk_label: label,
    risk_basis: risk === "breaking" ? "openapi:operation-removed" : "aps:endpoint.modified",
    detector: "aps@3",
    review_status: "new",
    review_reason: null,
    insight_note: null,
    before_no: null,
    after_no: null,
    evidence_available: false,
    detail: { message: `Change ${id}` },
  };
}

async function mockInbox(page: Page): Promise<{ reviewed: number[] }> {
  const seen = { reviewed: [] as number[] };
  const items = [
    item(3, "breaking", "Breaking", "DELETE /v1/items/{id}"),
    item(2, "potential_breaking", "May break", "GET /v1/items"),
    item(1, "docs_only", "Docs", "Overview"),
  ];
  await page.route("**/api/watchlists", (r) => r.fulfill({ json: { items: [] } }));
  await page.route("**/api/inbox?**", (r) =>
    r.fulfill({ json: { items, total: items.length, limit: 100, offset: 0 } }),
  );
  await page.route("**/api/inbox/review", async (r) => {
    const body = r.request().postDataJSON() as { ids: number[] };
    seen.reviewed.push(...body.ids);
    await r.fulfill({ json: { updated: body.ids.length, previous: { [body.ids[0]]: "new" } } });
  });
  return seen;
}

test.describe("inbox", () => {
  test("shows risk as text, moves with j and k, reviews with r, and is axe clean", async ({ page }) => {
    const seen = await mockInbox(page);
    await page.goto("/inbox");
    const list = page.getByRole("list", { name: "Changes to review" });
    await expect(list.getByText(/Breaking/).first()).toBeVisible({ timeout: 15_000 });
    await expect(list.getByText("May break")).toBeVisible();
    await expect(list.getByText(/Docs/).first()).toBeVisible();

    await page.keyboard.press("j");
    await expect(list.getByRole("button", { name: /DELETE \/v1\/items/ })).toHaveAttribute(
      "aria-current",
      "true",
    );
    await page.keyboard.press("j");
    await expect(list.getByRole("button", { name: /GET \/v1\/items/ })).toHaveAttribute(
      "aria-current",
      "true",
    );
    await expect(page.getByRole("complementary", { name: "Evidence" })).toContainText(
      "Evidence unavailable",
    );

    const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
    expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);

    await page.keyboard.press("r");
    await expect.poll(() => seen.reviewed).toEqual([2]);
    await expect(page.getByRole("status")).toContainText("Marked reviewed");
    await expect(page.getByRole("button", { name: "Undo" })).toBeEnabled();
  });

  test("shortcuts do not fire while typing in a field", async ({ page }) => {
    const seen = await mockInbox(page);
    await page.goto("/inbox");
    await expect(page.getByRole("list", { name: "Changes to review" })).toBeVisible({ timeout: 15_000 });
    await page.keyboard.press("j");
    await page.getByRole("combobox", { name: "Risk" }).focus();
    await page.keyboard.press("r");
    expect(seen.reviewed).toEqual([]);
  });
});

test("the Overview explains a workspace folder that still has the old name", async ({ page }) => {
  await page.route("**/api/system/health", async (r) => {
    const res = await r.fetch();
    const body = await res.json();
    await r.fulfill({ response: res, json: { ...body, workspace_migration_pending: true } });
  });
  await page.goto("/");
  await expect(page.getByText("Workspace folder still has the old name")).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("apiripple workspace migrate")).toBeVisible();
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
});
