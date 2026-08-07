import { expect, test } from "@playwright/test";

const instrumentId = "20000000-0000-0000-0000-000000000002";

test("user can open a real account position and record a trade", async ({ page }) => {
  let tradeBody: Record<string, unknown> | null = null;
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/auth/me") {
      await route.fulfill({
        json: {
          id: "10000000-0000-0000-0000-000000000001",
          email: "portfolio@example.com",
          is_admin: false,
          created_at: new Date().toISOString(),
        },
      });
      return;
    }
    if (url.pathname === "/api/v1/accounts" && request.method() === "GET") {
      await route.fulfill({
        json: [
          {
            id: "50000000-0000-0000-0000-000000000001",
            name: "长期账户",
            currency: "CNY",
            status: "ACTIVE",
            commission_rate: "0.00030000",
            minimum_commission: "5.000000",
            version: 1,
            cash_balance: "97994.980000",
            positions: [
              {
                id: "60000000-0000-0000-0000-000000000001",
                account_id: "50000000-0000-0000-0000-000000000001",
                instrument_id: instrumentId,
                quantity: "200.000000",
                sellable_quantity: "0.000000",
                total_cost: "2005.020000",
                average_cost: "10.025100",
                realized_pnl: "0.000000",
                dividend_income: "0.000000",
                version: 1,
                instrument: {
                  id: instrumentId,
                  exchange: "SZSE",
                  symbol: "000001",
                  canonical_code: "000001.SZ",
                  name: "平安银行",
                  security_type: "STOCK",
                  board: "MAIN",
                  status: "LISTED",
                  currency: "CNY",
                  lot_size: 100,
                  price_tick: "0.01",
                  is_st: false,
                  listed_on: "1991-04-03",
                  delisted_on: null,
                  source: "TEST",
                  source_updated_at: null,
                },
              },
            ],
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ],
      });
      return;
    }
    if (url.pathname === "/api/v1/stocks/search") {
      await route.fulfill({
        json: [
          {
            id: instrumentId,
            canonical_code: "000001.SZ",
            name: "平安银行",
          },
        ],
      });
      return;
    }
    if (url.pathname.endsWith("/trades") && request.method() === "POST") {
      tradeBody = request.postDataJSON() as Record<string, unknown>;
      await route.fulfill({ status: 201, json: {} });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/portfolio");
  await expect(page.getByRole("heading", { name: "长期账户" })).toBeVisible();
  await expect(page.getByText("200 股/份")).toBeVisible();
  await page.getByRole("button", { name: "记录成交" }).click();
  await page.getByLabel("股票或ETF").selectOption(instrumentId);
  await page.getByLabel("成交价（元）").fill("10.00");
  await page.getByLabel("数量（股/份）").fill("100");
  await page.getByRole("button", { name: "确认记录成交" }).click();

  await expect.poll(() => tradeBody).not.toBeNull();
  expect(tradeBody?.instrument_id).toBe(instrumentId);
  expect(tradeBody?.fee_mode).toBe("AUTO");
  expect(tradeBody?.quantity).toBe("100");
});
