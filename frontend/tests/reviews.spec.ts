import { expect, test } from "@playwright/test";

const cycleId = "70000000-0000-0000-0000-000000000001";
const cycle = {
  id: cycleId,
  account_id: "50000000-0000-0000-0000-000000000001",
  instrument_id: "20000000-0000-0000-0000-000000000002",
  cycle_no: 1,
  status: "CLOSED",
  opened_at: "2026-08-03T02:00:00Z",
  closed_at: "2026-08-04T02:00:00Z",
  opening_trade_id: "80000000-0000-0000-0000-000000000001",
  closing_trade_id: "80000000-0000-0000-0000-000000000002",
  invested_cost: "1005.010000",
  realized_pnl: "88.940000",
  dividend_income: "0.000000",
  version: 1,
  instrument: {
    id: "20000000-0000-0000-0000-000000000002",
    canonical_code: "000001.SZ",
    name: "平安银行",
  },
  trades: [],
  review: null,
};

test("closed investment can autosave a review draft", async ({ page }) => {
  let saved: Record<string, unknown> | null = null;
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/auth/me") {
      await route.fulfill({
        json: {
          id: "10000000-0000-0000-0000-000000000001",
          email: "review@example.com",
          is_admin: false,
          created_at: new Date().toISOString(),
        },
      });
      return;
    }
    if (url.pathname === `/api/v1/investments/${cycleId}`) {
      await route.fulfill({ json: cycle });
      return;
    }
    if (url.pathname.endsWith("/review/draft") && request.method() === "PUT") {
      saved = request.postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        json: {
          id: "90000000-0000-0000-0000-000000000001",
          cycle_id: cycleId,
          status: "DRAFT",
          ...saved,
          draft_version: 1,
          published_version_count: 0,
          last_published_draft_version: 0,
          updated_at: new Date().toISOString(),
          versions: [],
        },
      });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto(`/review/investments/${cycleId}`);
  await expect(page.getByRole("heading", { name: "平安银行" })).toBeVisible();
  await page.getByLabel("计划执行评分").selectOption("4");
  await page.getByLabel("最终结果").fill("按计划完成一次完整投资。");
  await page.getByLabel("这次学到了什么").fill("以后继续在行动前写清退出条件。");

  await expect(page.getByText("已自动保存")).toBeVisible({ timeout: 3000 });
  expect(saved?.plan_adherence).toBe(4);
  expect(saved?.outcome_summary).toBe("按计划完成一次完整投资。");
});
