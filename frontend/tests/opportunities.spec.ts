import { expect, test } from "@playwright/test";

test("opportunity pool records and splits price-waiting and long-term stocks", async ({ page }) => {
  const waiting = {
    id: "opp-1", status: "WAITING", track_type: "WAITING_PRICE", target_buy_price: "86.500000",
    priority: 1, research_reason: "盈利修复进入验证阶段", next_action: "等待价格回到估值区间",
    review_at: "2026-09-01T01:00:00Z", tags: ["现金流"], version: 1,
    updated_at: "2026-08-12T01:00:00Z",
    instrument: { id: "stock-1", name: "招商银行", canonical_code: "600036.SH" },
  };
  const observing = {
    ...waiting, id: "opp-2", track_type: "LONG_TERM", target_buy_price: null, priority: 3,
    research_reason: "行业空间明确但估值方法仍需验证", next_action: "阅读行业数据",
    instrument: { id: "stock-2", name: "中际旭创", canonical_code: "300308.SZ" },
  };
  await page.route("**/api/v2/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v2/auth/me") return route.fulfill({ json: { id: "user-1", email: "investor@example.com", is_admin: false, created_at: new Date().toISOString() } });
    if (url.pathname === "/api/v2/notifications/summary") return route.fulfill({ json: { unread_count: 0 } });
    if (url.pathname === "/api/v2/opportunities") return route.fulfill({ json: [waiting, observing] });
    return route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/tools/opportunities");
  await expect(page.getByRole("heading", { name: "发现与跟踪" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "等待价格进行买入" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "长期观察" })).toBeVisible();
  await expect(page.getByText("¥86.50")).toBeVisible();
  await page.getByRole("button", { name: "记录新标的" }).click();
  await expect(page.getByRole("region", { name: "记录新标的" })).toBeVisible();
  await expect(page.getByLabel("跟踪方式")).toBeVisible();
  await expect(page.getByRole("link", { name: "进入招商银行个股档案" })).toHaveAttribute("href", "/tools/stocks/stock-1");
});
