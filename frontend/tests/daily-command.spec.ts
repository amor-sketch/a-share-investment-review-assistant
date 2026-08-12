import { expect, test } from "@playwright/test";

test("four daily command modules expose the complete investment loop", async ({ page }) => {
  const instrumentId = "20000000-0000-0000-0000-000000000001";
  const tradeId = "30000000-0000-0000-0000-000000000001";
  let reviewSaved = false;
  await page.route("**/api/v2/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "user-1", email: "investor@example.com", is_admin: false, created_at: "2026-01-01T00:00:00Z" } });
      return;
    }
    if (path === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (path === "/api/v2/war-room") {
      await route.fulfill({ json: {
        as_of: "2026-08-12T00:00:00Z",
        market_as_of: "2026-08-12T00:00:00Z",
        account_facts: { status: "VERIFIED", as_of: "2026-08-12T00:00:00Z", open_reconciliation_count: 0, unverified_trade_count: 0 },
        performance: {
          benchmark: { code: "000905.SH", name: "中证500" },
          data_status: "COMPLETE",
          series: [
            { date: "2026-01-05", account_nav: "1", benchmark_nav: "1", total_assets: "500000" },
            { date: "2026-08-11", account_nav: "1.12", benchmark_nav: "1.05", total_assets: "560000" },
          ],
          metrics: { position_value: "360000", available_cash: "200000", unrealized_pnl: "35000", realized_pnl: "18000", after_tax_dividend: "7000" },
        },
        portfolio_structure: [
          { role: "FORWARD", value: "160000", ratio: "0.285714" },
          { role: "MIDFIELD", value: "120000", ratio: "0.214286" },
          { role: "DEFENSE", value: "80000", ratio: "0.142857" },
          { role: "UNCLASSIFIED", value: "0", ratio: "0" },
          { role: "CASH", value: "200000", ratio: "0.357143" },
        ],
        summary: { cash: "200000", market_value: "360000", total_assets: "560000", position_count: 1, unknown_price_count: 0 },
        trade_execution: [{ trigger_id: "trigger-1", instrument_id: instrumentId, name: "中际旭创", code: "300308.SZ", status: "OPEN", observed_price: "138.50", triggered_at: "2026-08-11T02:00:00Z" }],
        major_risks: [{ kind: "UNPLANNED", label: "无投前确认成交", count: 1 }],
        near_buy_levels: [{ instrument_id: instrumentId, name: "中际旭创", code: "300308.SZ", level: "B1", target_price: "135", latest_price: "138.50", distance: "0.025926" }],
        positions: [{ instrument_id: instrumentId, instrument: { name: "中际旭创", canonical_code: "300308.SZ" }, quantity: "1000", sellable_quantity: "1000", average_cost: "120", latest_close: "138.50", market_value: "138500", unrealized_pnl: "18500", realized_pnl: "0", bear_price: "110", base_price: "145", bull_price: "180", valuation_valid_until: "2026-12-31T00:00:00Z" }],
      } });
      return;
    }
    if (path === "/api/v2/risk") {
      await route.fulfill({ json: {
        as_of: "2026-08-12T00:00:00Z",
        market_as_of: "2026-08-12T00:00:00Z",
        account_facts: { status: "VERIFIED", as_of: "2026-08-12T00:00:00Z", open_reconciliation_count: 0, unverified_trade_count: 0 },
        quantitative: { status: "COMPLETE", engine: "Riskfolio-Lib 7.3.0", sample_days: 120, required_days: 60, annualized_volatility: "0.245", cvar_95_daily: "0.031", maximum_drawdown: "0.182", risk_contributions: [{ instrument_id: instrumentId, contribution: "1" }] },
        metrics: { cash_ratio: "0.357143", largest_position_ratio: "0.247321", t1_locked_quantity: "0", stale_price_count: 0, stale_valuation_count: 0, unplanned_trade_count: 1, reconciliation_issue_count: 0 },
        limits: {},
        positions: [{ instrument_id: instrumentId, instrument: { name: "中际旭创", canonical_code: "300308.SZ" }, quantity: "1000", sellable_quantity: "1000", average_cost: "120", latest_close: "138.50", market_value: "138500", unrealized_pnl: "18500", realized_pnl: "0", bear_price: "110", base_price: "145", bull_price: "180", valuation_valid_until: "2026-12-31T00:00:00Z", weight: "0.247321", bear_downside: "-0.205776", risk_contribution: "1" }],
      } });
      return;
    }
    if (path === "/api/v2/today") {
      await route.fulfill({ json: {
        as_of: "2026-08-12T00:00:00Z",
        review_plan: [{ id: "task-1", instrument_id: instrumentId, instrument: { name: "中际旭创", canonical_code: "300308.SZ" }, due_at: "2026-08-12T01:00:00Z", overdue: true, judgment_version: 2, thesis: "AI算力需求持续，但必须验证订单兑现。", invalidation_conditions: "连续两个季度收入低于计划。" }],
        must_handle: [], today_plan: [], backlog_count: 0,
        system_counts: { expired_plans: 1, unconfirmed_triggers: 1 },
      } });
      return;
    }
    if (path === "/api/v2/review-day" && request.method() === "GET") {
      await route.fulfill({ json: {
        as_of: "2026-08-12T00:00:00Z",
        overview: { due_judgment_reviews: 1, open_confirmations: 1, due_execution_checks: reviewSaved ? 0 : 1, completed_execution_checks: reviewSaved ? 1 : 0, unplanned_trades: 0, unverified_trades: 0, reconciliation_issues: 0 },
        execution_checks: [{
          trade_id: tradeId, instrument_id: instrumentId, instrument: { name: "中际旭创", canonical_code: "300308.SZ" }, trade_date: "2026-05-05", side: "BUY", price: "120", quantity: "1000", horizon: 30, target_date: "2026-06-17", due: true, status: reviewSaved ? "COMPLETED" : "PENDING", version: reviewSaved ? 1 : 0, conclusion: reviewSaved ? "结果已核对" : "", discipline_note: "", next_improvement: "",
          process_evidence: { judgment: { status: "PRESENT", reason: null }, valuation: { status: "PRESENT", reason: null }, plan: { status: "PRESENT", reason: null }, confirmation: { status: "PRESENT", reason: null }, execution_consistency: { status: "PASS", reason: null } },
          market_evidence: { status: "COMPLETE", stock_return: "0.18", excess_return: "0.07" },
        }],
      } });
      return;
    }
    if (path === `/api/v2/review-day/executions/${tradeId}/30` && request.method() === "PUT") {
      reviewSaved = true;
      await route.fulfill({ json: { id: "review-1", status: "COMPLETED", version: 1 } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/war-room");
  await expect(page.getByRole("heading", { name: "投资以来净值" })).toBeVisible();
  await expect(page.getByText("税后分红", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "触发与投前确认" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "距买入档位15%以内" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "1 只持仓" })).toBeVisible();

  await page.getByRole("link", { name: "风险", exact: true }).click();
  await expect(page.getByText("Riskfolio-Lib 7.3.0", { exact: true })).toBeVisible();
  await expect(page.getByText("年化波动", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "谁在主导组合波动" })).toBeVisible();

  await page.getByRole("link", { name: "今日", exact: true }).click();
  await expect(page.getByRole("heading", { name: "到期判断与未来7天安排" })).toBeVisible();
  await expect(page.getByRole("link", { name: "开始复核" })).toHaveAttribute("href", `/tools/stocks/${instrumentId}?tab=research`);
  await expect(page.getByText("完成复核", { exact: true })).toHaveCount(0);

  await page.getByRole("link", { name: "复盘", exact: true }).click();
  await expect(page.getByRole("heading", { name: "交易计划30 / 60 / 90个交易日复盘" })).toBeVisible();
  await page.getByRole("button", { name: "完成复盘" }).click();
  const dialog = page.getByRole("dialog", { name: "中际旭创 30天复盘" });
  await dialog.getByPlaceholder("这笔计划到当前周期的客观结果是什么？").fill("结果已核对");
  await dialog.getByPlaceholder("计划、确认和实际执行是否一致？").fill("执行一致");
  await dialog.getByPlaceholder("下一次遇到类似场景要如何处理？").fill("继续按计划执行");
  await dialog.getByRole("button", { name: "保存复盘" }).click();
  await expect(page.getByRole("button", { name: "查看复盘" })).toBeVisible();
});
