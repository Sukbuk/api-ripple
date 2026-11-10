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
    // Today also has the overview's status banner, so pick the feed's live region by its text.
    await expect(page.getByRole("status").filter({ hasText: "Marked reviewed" })).toBeVisible();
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
  // The health poll keeps firing; a fetch still in flight would fail the next test.
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

async function axeClean(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).disableRules(["color-contrast"]).analyze();
  expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
}

test.describe("inbox extras", () => {
  test("creates a watchlist from rules typed as text", async ({ page }) => {
    await mockInbox(page);
    const lists: unknown[] = [];
    let posted: { name: string; rules: Record<string, string[]> } | null = null;
    await page.route("**/api/watchlists", async (r) => {
      if (r.request().method() === "POST") {
        posted = r.request().postDataJSON();
        const made = { id: 9, name: posted!.name, notes: "", rules: posted!.rules, unread: 0 };
        lists.push(made);
        await r.fulfill({ status: 201, json: made });
      } else {
        await r.fulfill({ json: { items: lists } });
      }
    });
    await page.goto("/inbox");
    await page.getByRole("button", { name: "Manage watchlists" }).click();
    const dialog = page.getByRole("dialog", { name: "Watchlists" });
    await expect(dialog.getByText("No watchlists yet")).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole("button", { name: "New watchlist" }).click();
    await expect(dialog.getByRole("button", { name: "Save watchlist" })).toBeDisabled();
    await dialog.getByLabel("Name").fill("Items API");
    await dialog.getByLabel("Path prefixes").fill("/v1/items, /data/v1");
    await dialog.getByLabel("Risks").fill("breaking");
    await axeClean(page);
    await dialog.getByRole("button", { name: "Save watchlist" }).click();
    await expect(dialog.getByRole("list", { name: "Your watchlists" })).toContainText("Items API");
    expect(posted!.rules.path_prefixes).toEqual(["/v1/items", "/data/v1"]);
    expect(posted!.rules.risks).toEqual(["breaking"]);
    expect(posted!.rules.domains).toEqual([]);
    await dialog.getByRole("button", { name: "Delete Items API" }).click();
    await expect(dialog.getByText("Changes and insights are kept")).toBeVisible();
  });

  test("groups changes and shows every row of a group", async ({ page }) => {
    await mockInbox(page);
    await page.route("**/api/inbox/groups?**", (r) =>
      r.fulfill({
        json: {
          groups: [
            { run_id: 4, source_id: "guides", change_type: "prose", technical_risk: "docs_only", count: 12, pages: 5, first_id: 1, last_id: 12 },
          ],
        },
      }),
    );
    await page.goto("/inbox");
    await page.getByRole("button", { name: "Group changes" }).click();
    await expect(page.getByText("12 docs prose changes in guides")).toBeVisible({ timeout: 15_000 });
    await axeClean(page);
    const request = page.waitForRequest((q) => q.url().includes("/api/inbox?") && q.url().includes("run_id=4"));
    await page.getByRole("button", { name: /Show all: 12 docs prose changes/ }).click();
    const url = (await request).url();
    expect(url).toContain("source_id=guides");
    expect(url).toContain("risk=docs_only");
    await expect(page.getByRole("list", { name: "Changes to review" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Clear group filter" })).toBeVisible();
  });

  test("lists active mutes with an end date and removes one", async ({ page }) => {
    await mockInbox(page);
    let mutes = [
      { id: 5, scope_kind: "page_key", scope_value: "k2", reason: "noisy", expires_at: "2026-11-07T10:00:00+00:00" },
    ];
    await page.route("**/api/inbox/mutes", (r) => r.fulfill({ json: { items: mutes } }));
    await page.route("**/api/inbox/mutes/5", async (r) => {
      mutes = [];
      await r.fulfill({ status: 204 });
    });
    await page.goto("/inbox");
    const panel = page.getByRole("region", { name: "Active mutes" });
    await expect(panel).toContainText("Until 2026-11-07", { timeout: 15_000 });
    await expect(panel).toContainText("noisy");
    await axeClean(page);
    await panel.getByRole("button", { name: "Remove mute on k2" }).click();
    await expect(panel).toContainText("Nothing is muted");
  });

  test("shows a read-only insight preview and never runs markup in it", async ({ page }) => {
    await page.route("**/api/watchlists", (r) => r.fulfill({ json: { items: [] } }));
    const withInsight = { ...item(7, "potential_breaking", "May break", "GET /v1/items"), insight_note: "Items/_Insights/2026-10-30 Scope.md" };
    await page.route("**/api/inbox?**", (r) =>
      r.fulfill({ json: { items: [withInsight], total: 1, limit: 100, offset: 0 } }),
    );
    await page.route("**/api/vault/file?**", (r) =>
      r.fulfill({
        json: {
          path: "Items/_Insights/2026-10-30 Scope.md",
          content: "---\ntype: insight\n---\n## Interpretation\n\nMy reading.\n\n<script>window.__ran = true</script>\n",
          etag: "x",
          owner: "user",
          frontmatter: { type: "insight" },
        },
      }),
    );
    await page.goto("/inbox");
    await page.getByRole("button", { name: /GET \/v1\/items/ }).click();
    const preview = page.getByRole("region", { name: "Insight preview" });
    await expect(preview.getByText("My reading.")).toBeVisible({ timeout: 15_000 });
    await expect(preview.getByRole("link", { name: "Open in vault" })).toHaveAttribute(
      "href",
      /\/library\/Items\/_Insights\/2026-10-30%20Scope\.md/,
    );
    expect(await page.evaluate(() => (window as unknown as { __ran?: boolean }).__ran)).toBeUndefined();
    await axeClean(page);
  });
});
