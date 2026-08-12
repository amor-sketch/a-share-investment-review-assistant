import { expect, test } from "@playwright/test";

test("V2 daily navigation and professional tools stay keyboard accessible", async ({ page }) => {
  await page.route("**/api/v2/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({
        json: {
          id: "10000000-0000-0000-0000-000000000002",
          email: "investor@example.com",
          is_admin: false,
          created_at: new Date().toISOString(),
        },
      });
      return;
    }
    if (path === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (path === "/api/v2/war-room") {
      await route.fulfill({
        json: {
          as_of: new Date().toISOString(),
          market_as_of: new Date().toISOString(),
          account_facts: { status: "VERIFIED", as_of: new Date().toISOString(), open_reconciliation_count: 0, unverified_trade_count: 0 },
          summary: {
            cash: "0",
            market_value: "0",
            total_assets: "0",
            position_count: 0,
            unknown_price_count: 0,
          },
          performance: {
            benchmark: { code: "000905.SH", name: "中证500" },
            data_status: "COMPLETE",
            series: [
              { date: "2026-01-05", account_nav: "1", benchmark_nav: "1", total_assets: "500000" },
              { date: "2026-08-11", account_nav: "1.08", benchmark_nav: "1.03", total_assets: "540000" },
            ],
            metrics: {
              position_value: "0",
              available_cash: "0",
              unrealized_pnl: "0",
              realized_pnl: "0",
              after_tax_dividend: "0",
            },
          },
          portfolio_structure: [
            { role: "FORWARD", value: "0", ratio: null },
            { role: "MIDFIELD", value: "0", ratio: null },
            { role: "DEFENSE", value: "0", ratio: null },
            { role: "UNCLASSIFIED", value: "0", ratio: null },
            { role: "CASH", value: "0", ratio: null },
          ],
          trade_execution: [],
          major_risks: [],
          near_buy_levels: [],
          positions: [],
          recent_decisions: [],
        },
      });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/war-room");
  for (const label of ["作战室", "风险", "今日", "复盘"]) {
    await expect(page.getByRole("link", { name: label, exact: true })).toBeVisible();
  }

  await page.getByRole("button", { name: /专业工具/ }).click();
  const dialog = page.getByRole("dialog", { name: "专业工具" });
  await expect(dialog).toBeVisible();
  for (const label of ["机会池", "个股档案", "投资记忆", "交易复盘", "账户事实"]) {
    await expect(dialog.getByRole("link", { name: new RegExp(`^${label}`) })).toBeVisible();
  }
  await expect(dialog.getByText("决策质量", { exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  await page.keyboard.press("Control+k");
  await expect(page.getByText("全局股票搜索")).toBeVisible();
  await expect(page.getByRole("button", { name: "关闭搜索" })).toBeVisible();
});

test("stock dossier exposes the five daily work surfaces", async ({ page }) => {
  const instrumentId = "23099b1a-7dba-4fe6-b357-54b8e4475a00";
  let positionPlanVersion = 0;
  await page.route("**/api/v2/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "user-1", email: "investor@example.com", is_admin: false, created_at: new Date().toISOString() } });
      return;
    }
    if (path === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (path === `/api/v2/stocks/${instrumentId}`) {
      await route.fulfill({ json: { id: instrumentId, exchange: "SSE", symbol: "600036", canonical_code: "600036.SH", name: "招商银行", security_type: "STOCK", board: "MAIN", status: "LISTED", currency: "CNY", lot_size: 100, price_tick: "0.01", is_st: false, listed_on: "2002-04-09", delisted_on: null, source: "TEST", source_updated_at: null, watchlist: null } });
      return;
    }
    if (path === `/api/v2/stocks/${instrumentId}/snapshot`) {
      await route.fulfill({ json: { instrument_id: instrumentId, latest_price: "38.95", market_date: "2026-08-11", quantity: "3200", sellable_quantity: "3200", average_cost: "36.20", total_cost: "115840", market_value: "124640", unrealized_pnl: "8800", holding_return: "0.075966", portfolio_weight: "0.24928", realized_pnl: "1260", account_count: 1 } });
      return;
    }
    if (path === `/api/v2/stocks/${instrumentId}/position-plan`) {
      const request = route.request();
      const body = request.method() === "PUT" ? request.postDataJSON() as Record<string, unknown> : null;
      if (body) positionPlanVersion += 1;
      await route.fulfill({ json: {
        id: body ? "position-plan-1" : null,
        instrument_id: instrumentId,
        version: positionPlanVersion,
        portfolio_role: body?.portfolio_role ?? null,
        target_quantity: body?.target_quantity ?? "0",
        target_weight: body?.target_weight ?? "0",
        levels: body?.levels ?? (["BUY", "SELL"] as const).flatMap((side) => Array.from({ length: 4 }, (_, index) => ({ id: null, side, level_no: index + 1, price: null, quantity: null, status: "UNTRIGGERED", trigger_id: null, confirmation_status: null }))),
        updated_at: body ? new Date().toISOString() : null,
      } });
      return;
    }
    if (path.endsWith("/judgment")) { await route.fulfill({ json: null }); return; }
    if (path.endsWith("/valuation")) { await route.fulfill({ status: 404, json: { detail: { message: "尚未建立估值" } } }); return; }
    if (path.endsWith("/plans") || path.startsWith("/api/v2/timeline")) { await route.fulfill({ json: { items: [], next_cursor: null } }); return; }
    if (path === "/api/v2/positions") { await route.fulfill({ json: [] }); return; }
    if (path === "/api/v2/today") { await route.fulfill({ json: { must_handle: [], today_plan: [], backlog_count: 0, system_counts: { expired_plans: 0, unconfirmed_triggers: 0 } } }); return; }
    if (path === "/api/v2/decision-tasks") { await route.fulfill({ json: { review_tasks: [], open_triggers: [], expiring_plans: [] } }); return; }
    if (path === "/api/v2/account-facts") { await route.fulfill({ json: { accounts: [], trades: [], ledger_entries: [] } }); return; }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto(`/tools/stocks/${instrumentId}`);
  await expect(page.getByRole("heading", { name: "招商银行", level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "持仓核心指标" })).toContainText("3,200 股");
  await expect(page.getByRole("region", { name: "持仓核心指标" })).toContainText("7.60%");
  for (const label of ["总览", "时间线", "深度研究", "提醒", "持仓与流水"]) {
    await expect(page.getByRole("button", { name: label, exact: true })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "标的定位与持仓计划" })).toBeVisible();
  await expect(page.getByText("当前估值与计划档位", { exact: true })).toHaveCount(0);
  await page.getByLabel("组合分类").selectOption("FORWARD");
  await page.getByLabel("目标股数").fill("5000");
  await page.getByLabel("目标权重").fill("20");
  await page.getByLabel("买入1档价格").fill("36.50");
  await page.getByLabel("买入1档股数").fill("500");
  await page.getByRole("button", { name: "保存持仓计划" }).click();
  await expect(page.getByText("已保存", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "时间线", exact: true }).click();
  await expect(page.getByRole("heading", { name: "招商银行", level: 2 })).toBeVisible();
  await expect(page.getByRole("region", { name: "新增投资记忆" })).toBeVisible();
  await page.getByRole("button", { name: "深度研究", exact: true }).click();
  await expect(page.getByText("核心判断", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("行动计划", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "提醒", exact: true }).click();
  await expect(page.getByRole("heading", { name: "股票提醒" })).toBeVisible();
  await page.getByRole("button", { name: "持仓与流水", exact: true }).click();
  await expect(page.getByRole("heading", { name: "账户持仓与事实流水" })).toBeVisible();
});

test("stock dossier library opens existing records without a second search", async ({ page }) => {
  const heldId = "23099b1a-7dba-4fe6-b357-54b8e4475a00";
  const marketId = "34099b1a-7dba-4fe6-b357-54b8e4475a01";
  await page.route("**/api/v2/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "user-1", email: "investor@example.com", is_admin: false, created_at: new Date().toISOString() } });
      return;
    }
    if (url.pathname === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (url.pathname === "/api/v2/dossiers") {
      await route.fulfill({ json: {
        held_count: 1,
        other_count: 0,
        next_cursor: null,
        items: [{
          instrument: { id: heldId, exchange: "SSE", symbol: "600036", canonical_code: "600036.SH", name: "招商银行", security_type: "STOCK", board: "MAIN", status: "LISTED", currency: "CNY", lot_size: 100, price_tick: "0.01", is_st: false, listed_on: "2002-04-09", delisted_on: null, source: "TEST", source_updated_at: null },
          is_held: true,
          quantity: "3200",
          total_cost: "115840",
          market_value: "124640",
          unrealized_pnl: "8800",
          holding_return: "0.075966",
          latest_price: "38.95",
          market_date: "2026-08-11",
          portfolio_role: "MIDFIELD",
          judgment_status: "PUBLISHED",
          valuation_status: "PUBLISHED",
          position_plan_version: 2,
          watchlisted: true,
          opportunity_status: null,
          record_types: ["POSITION", "TRADE", "JUDGMENT", "VALUATION", "POSITION_PLAN"],
          last_activity_at: "2026-08-11T03:00:00Z",
        }],
      } });
      return;
    }
    if (url.pathname === "/api/v2/stocks/search") {
      await route.fulfill({ json: [{ id: marketId, exchange: "SZSE", symbol: "300308", canonical_code: "300308.SZ", name: "中际旭创", security_type: "STOCK", board: "CHINEXT", status: "LISTED", currency: "CNY", lot_size: 100, price_tick: "0.01", is_st: false, listed_on: "2012-04-10", delisted_on: null, source: "TEST", source_updated_at: null }] });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/tools/stocks");
  await expect(page.getByRole("heading", { name: "当前持仓" })).toBeVisible();
  await expect(page.getByRole("link", { name: "打开招商银行个股档案" })).toContainText("3,200 股");
  await page.getByLabel("搜索已有档案或全市场股票").fill("中际旭创");
  await expect(page.getByRole("heading", { name: "全市场搜索" })).toBeVisible();
  await expect(page.getByRole("link", { name: /中际旭创/ })).toBeVisible();
  await page.getByLabel("搜索已有档案或全市场股票").fill("");
  await page.getByRole("link", { name: "打开招商银行个股档案" }).click();
  await expect(page).toHaveURL(new RegExp(`/tools/stocks/${heldId}$`));

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goBack();
  await expect(page.getByRole("link", { name: "打开招商银行个股档案" })).toBeVisible();
  await expect(page.getByText("中场", { exact: true })).toBeVisible();
});
