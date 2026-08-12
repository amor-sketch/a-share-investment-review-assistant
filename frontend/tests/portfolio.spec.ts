import { expect, test } from "@playwright/test";

test("account facts show real cash and reconciliation state", async ({ page }) => {
  await page.route("**/api/v2/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "10000000-0000-0000-0000-000000000001", email: "facts@example.com", is_admin: false, created_at: new Date().toISOString() } });
      return;
    }
    if (path === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (path === "/api/v2/account-facts") {
      await route.fulfill({ json: {
        accounts: [{
          id: "50000000-0000-0000-0000-000000000001",
          name: "长期账户",
          currency: "CNY",
          status: "ACTIVE",
          cash: "97994.980000",
          opening_snapshot: null,
          positions: [],
          summary: {
            cash: "97994.980000",
            market_value: "11000.000000",
            total_assets: "108994.980000",
            cumulative_fees: "5.020000",
            cumulative_taxes: "0.000000",
            net_dividends: "100.000000",
            position_count: 1,
            unknown_price_count: 0,
            market_as_of: "2026-08-11",
            facts_status: "VERIFIED",
            facts_as_of: "2026-08-11T08:00:00Z",
            open_reconciliation_count: 0,
          },
        }],
        ledger_entries: [{
          id: "53000000-0000-0000-0000-000000000001",
          account_id: "50000000-0000-0000-0000-000000000001",
          trade_id: null,
          company_action_id: "54000000-0000-0000-0000-000000000001",
          entry_type: "DIVIDEND",
          amount: "100.000000",
          occurred_at: "2026-08-11T05:00:00Z",
          description: "测试股票现金分红",
          reversed: false,
          instrument: { id: "20000000-0000-0000-0000-000000000001", name: "测试股票", canonical_code: "600000.SH" },
        }],
        trades: [{
          id: "55000000-0000-0000-0000-000000000001",
          account_id: "50000000-0000-0000-0000-000000000001",
          trade_date: "2026-08-10",
          executed_at: "2026-08-10T02:00:00Z",
          side: "BUY",
          source: "MANUAL",
          price: "10.000000",
          quantity: "100.000000",
          gross_amount: "1000.000000",
          commission: "5.000000",
          transfer_fee: "0.020000",
          stamp_duty: "0.000000",
          other_fee: "0.000000",
          total_fees: "5.020000",
          net_cash_amount: "-1005.020000",
          reversed: false,
          instrument: { id: "20000000-0000-0000-0000-000000000001", name: "测试股票", canonical_code: "600000.SH" },
        }],
        connections: [{ id: "51000000-0000-0000-0000-000000000001", provider_name: "GENERIC_READ_ONLY", display_name: "只读账户", status: "ACTIVE", last_synced_at: "2026-08-11T03:00:00Z" }],
        sync_jobs: [{ id: "52000000-0000-0000-0000-000000000001", status: "SUCCEEDED", imported_count: 2, duplicate_count: 1, error_message: null }],
        reconciliations: [],
      } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/tools/account-facts");
  await expect(page.getByRole("heading", { name: "账户事实" })).toBeVisible();
  await expect(page.getByLabel("当前账户")).toHaveValue("50000000-0000-0000-0000-000000000001");
  await expect(page.getByText("¥97,994.98")).toBeVisible();
  await expect(page.getByText("¥108,994.98")).toBeVisible();
  await expect(page.getByRole("tab", { name: /买卖成交/ })).toBeVisible();
  await page.getByRole("tab", { name: /分红与税费/ }).click();
  await expect(page.getByText("测试股票现金分红").filter({ visible: true })).toBeVisible();
});

test("an empty account-facts page can create the first CNY account", async ({ page }) => {
  let accounts: Record<string, unknown>[] = [];
  await page.route("**/api/v2/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({ json: { id: "10000000-0000-0000-0000-000000000003", email: "facts@example.com", is_admin: false, created_at: new Date().toISOString() } });
      return;
    }
    if (path === "/api/v2/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    if (path === "/api/v2/accounts" && request.method() === "POST") {
      const body = request.postDataJSON() as Record<string, unknown>;
      accounts = [{
        id: "50000000-0000-0000-0000-000000000003",
        name: body.name,
        currency: "CNY",
        status: "ACTIVE",
        cash: body.opening_cash,
        opening_snapshot: null,
        positions: [],
        summary: {
          cash: body.opening_cash,
          market_value: "0",
          total_assets: body.opening_cash,
          cumulative_fees: "0",
          cumulative_taxes: "0",
          net_dividends: "0",
          position_count: 0,
          unknown_price_count: 0,
          market_as_of: null,
          facts_status: "PENDING",
          facts_as_of: null,
          open_reconciliation_count: 0,
        },
      }];
      await route.fulfill({ status: 201, json: accounts[0] });
      return;
    }
    if (path === "/api/v2/account-facts") {
      await route.fulfill({ json: { accounts, ledger_entries: [], trades: [], connections: [], sync_jobs: [], reconciliations: [] } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/tools/account-facts");
  await page.getByRole("button", { name: "创建第一个账户" }).click();
  await page.getByLabel("账户名称").fill("长期投资账户");
  await page.getByLabel("开户资金（元）").fill("100000");
  await page.getByRole("button", { name: "确认创建账户" }).click();
  await expect(page.getByLabel("当前账户")).toHaveValue("50000000-0000-0000-0000-000000000003");
  await expect(page.getByText("¥100,000.00").filter({ visible: true }).first()).toBeVisible();
});
