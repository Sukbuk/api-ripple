import { expect, test, type APIRequestContext } from "@playwright/test";

const SOURCE = "first_run_v1";

async function seedEnabledSource(request: APIRequestContext): Promise<void> {
  const config = {
    toc_base_url: "https://cdn.example.com/toc",
    page_base_url: "https://cdn.example.com/pages",
    portal_base_url: "https://aps.example.com/en/docs",
  };
  const created = await request.post("/api/registry/domains/aps/sources", {
    data: {
      id: SOURCE,
      display_name: "First-run fixture",
      adapter: "aps_toc",
      vault_subfolder: "First-run fixture",
      adapter_config: config,
      allowed_hosts: ["cdn.example.com", "aps.example.com"],
      enabled: true,
    },
  });
  expect([201, 409]).toContain(created.status());
  if (created.status() === 201) {
    const target = await request.post(`/api/registry/sources/${SOURCE}/targets`, {
      data: { role: "toc", url: `${config.toc_base_url}/${SOURCE}.json` },
    });
    expect(target.status()).toBe(201);
  } else {
    const patch = await request.patch(`/api/registry/sources/${SOURCE}`, {
      data: { enabled: true },
    });
    expect(patch.ok()).toBeTruthy();
  }
}

test.describe.configure({ mode: "serial" });

/** U3: empty workspace surfaces checklist + registry home, then first sync clears onboarding. */
test.describe("first-run onboarding", () => {
  test("today shows setup checklist and first-run guidance", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
    await expect(page.getByText(/A domain groups sources/i)).toBeVisible();
    await expect(page.getByText("Choose sources")).toBeVisible();
    await expect(page.getByRole("link", { name: "Review APS sources" })).toBeVisible();
    await page.getByRole("link", { name: "Weekly schedule" }).click();
    await expect(page).toHaveURL(/\/settings#schedule/);
    await page.goto("/");
    await page.getByRole("link", { name: "Vault folder" }).click();
    await expect(page).toHaveURL(/\/settings#vault/);
  });

  test("enable one source, run sync, checklist dismisses after success", async ({
    page,
    request,
  }) => {
    await seedEnabledSource(request);
    await page.goto("/");
    const runSync = page.locator("#main").getByRole("button", { name: "Run sync" });
    await expect(runSync).toBeVisible();
    await runSync.click();
    await expect
      .poll(
        async () => {
          const runs = await request.get("/api/registry/runs");
          if (!runs.ok()) return 0;
          const body = (await runs.json()) as { status: string }[] | { items?: { status: string }[] };
          const rows = Array.isArray(body) ? body : body.items ?? [];
          return rows.filter((r) => r.status === "success").length;
        },
        { timeout: 120_000 },
      )
      .toBeGreaterThan(0);
    await page.reload();
    await expect(page.getByText("Choose sources")).toHaveCount(0);
  });
});