import { expect, test, type Page } from "@playwright/test";

const trade = {
  trade_id: "80000000-0000-0000-0000-000000000001",
  account_id: "50000000-0000-0000-0000-000000000001",
  account_name: "长期投资账户",
  instrument: { id: "20000000-0000-0000-0000-000000000002", name: "中际旭创", canonical_code: "300308.SZ" },
  executed_at: "2026-01-05T06:55:00Z",
  trade_date: "2026-01-05",
  side: "BUY",
  price: "98.50",
  quantity: "100",
  total_fees: "5.10",
  source: "MANUAL",
  external_ref: "SIM-001",
  reversed: false,
  reversed_at: null,
  cycle_id: "70000000-0000-0000-0000-000000000001",
  horizons: {
    "5": { status: "COMPLETE", target_date: "2026-01-12", stock_close: "103.40", stock_return: "0.049746", benchmark_start_close: "7000", benchmark_close: "7070", benchmark_return: "0.01", excess_return: "0.039746" },
    "20": { status: "COMPLETE", target_date: "2026-02-02", stock_close: "109.00", stock_return: "0.106599", benchmark_start_close: "7000", benchmark_close: "7140", benchmark_return: "0.02", excess_return: "0.086599" },
    "60": { status: "PENDING", target_date: "2026-04-02", stock_close: null, stock_return: null, benchmark_start_close: null, benchmark_close: null, benchmark_return: null, excess_return: null },
  },
  buy_drawdown: { status: "PARTIAL", observed_days: 48, low_price: "91.20", low_date: "2026-01-08", drawdown: "-0.074112" },
  sell_path: null,
  system_tags: ["5D上涨", "5D跑赢", "20D上涨", "待观察"],
  manual_tags: ["计划内"],
  annotation_version: 1,
  evidence_status: "PENDING",
};

async function mockApi(page: Page) {
  await page.route("**/api/v2/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "user-1", email: "review@example.com", is_admin: false, created_at: new Date().toISOString() } });
      return;
    }
    if (path === "/api/v2/trade-results") {
      await route.fulfill({ json: { benchmark: { code: "000905.SH", name: "中证500" }, items: [trade], next_cursor: null } });
      return;
    }
    if (path === "/api/v2/trade-results/summary") {
      await route.fulfill({ json: {
        benchmark: { code: "000905.SH", name: "中证500" },
        period: { mode: "WINDOW", window_days: 90, date_from: "2026-05-14", date_to: "2026-08-11" },
        trade_count: 1,
        result_metrics: { outperformed_20d: { numerator: 1, denominator: 1, ratio: "1" }, average_buy_drawdown: { sample_count: 1, value: "-0.074112" }, sell_continued_rise: { numerator: 0, denominator: 0, ratio: null } },
        process_metrics: { plan_linked: { numerator: 1, denominator: 1, ratio: "1" }, pre_action_confirmed: { numerator: 1, denominator: 1, ratio: "1" }, execution_consistent: { numerator: 1, denominator: 1, ratio: "1" } },
        evidence_counts: { complete: 0, pending: 1, missing: 0 },
        system_tags: [{ tag: "20D跑赢", count: 1 }], manual_tags: [{ tag: "计划内", count: 1 }],
      } });
      return;
    }
    if (path.endsWith("/evidence")) {
      await route.fulfill({ json: { benchmark: { code: "000905.SH", name: "中证500" }, result: trade, formulas: { horizon_return: "目标交易日收盘价 / 成交价 - 1" }, data_sources: { stock: ["TUSHARE"], benchmark: ["TUSHARE"], trade: ["MANUAL"] }, links: [{ kind: "INVESTMENT_CYCLE", id: trade.cycle_id, label: "投资周期", occurred_at: null }], process_evidence: { judgment: { status: "PRESENT", record_id: "j1", reason: null }, valuation: { status: "PRESENT", record_id: "v1", reason: null }, plan: { status: "PRESENT", record_id: "p1", reason: null }, confirmation: { status: "PRESENT", record_id: "c1", reason: null }, execution_consistency: { status: "PASS", record_id: "p1", reason: null } } } });
      return;
    }
    if (path.endsWith("/tags") && request.method() === "PUT") {
      await route.fulfill({ json: { trade_id: trade.trade_id, tags: request.postDataJSON().tags, version: 2, updated_at: new Date().toISOString() } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });
}

test("trade review shows exact result columns and evidence drawer", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "desktop table assertion");
  await mockApi(page);
  await page.goto("/tools/trade-reviews");
  await expect(page.getByRole("heading", { name: "交易复盘" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "结果表现与过程纪律" })).toBeVisible();
  await expect(page.getByText("计划关联率", { exact: true })).toBeVisible();
  for (const column of ["日期", "股票名称", "方向", "5D", "20D", "60D", "跑赢大盘", "买后回撤", "卖后走势", "标签", "证据链"]) {
    await expect(page.getByRole("columnheader", { name: column })).toBeVisible();
  }
  await expect(page.getByRole("cell", { name: "中际旭创 300308.SZ" })).toBeVisible();
  await expect(page.getByText("待观察", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "查看证据" }).first().click();
  await expect(page.getByRole("dialog")).toContainText("成交证据");
  await expect(page.getByRole("dialog")).toContainText("过程核对");
  await expect(page.getByRole("dialog")).toContainText("目标交易日收盘价 / 成交价 - 1");
  await page.getByPlaceholder("例如：计划内 / 分批执行").fill("计划内 / 分批执行");
  await page.getByRole("button", { name: "保存标签" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("mobile keeps every performance metric in a trade card", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockApi(page);
  await page.goto("/tools/trade-reviews");
  const card = page.locator(".trade-card-list article");
  await expect(card).toBeVisible();
  for (const label of ["5D", "20D", "60D", "超额", "买后回撤"]) {
    await expect(card.getByText(label, { exact: false }).first()).toBeVisible();
  }
});

test("legacy decision quality URL redirects to the decision summary", async ({ page }) => {
  await mockApi(page);
  await page.goto("/tools/decision-quality");
  await expect(page).toHaveURL(/\/tools\/trade-reviews#decision-summary$/);
  await expect(page.getByRole("heading", { name: "结果表现与过程纪律" })).toBeVisible();
});
