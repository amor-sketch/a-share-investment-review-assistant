import { expect, test } from "@playwright/test";

const accountId = "50000000-0000-0000-0000-000000000001";
const jobId = "a0000000-0000-0000-0000-000000000001";
const preview = {
  id: jobId,
  account_id: accountId,
  filename: "trades.csv",
  status: "PREVIEWED",
  source_headers: ["证券代码", "买卖方向", "成交时间", "成交价格", "成交数量"],
  column_mapping: {
    code: "证券代码",
    side: "买卖方向",
    executed_at: "成交时间",
    price: "成交价格",
    quantity: "成交数量",
  },
  total_rows: 2,
  valid_rows: 2,
  duplicate_rows: 0,
  error_rows: 0,
  imported_rows: 0,
  error_summary: null,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  rows: [
    {
      id: "b0000000-0000-0000-0000-000000000001",
      row_no: 2,
      raw_data: {},
      normalized_data: {
        canonical_code: "000001.SZ",
        side: "BUY",
        quantity: "100",
      },
      status: "VALID",
      error_message: null,
      trade_id: null,
    },
  ],
};

test("CSV upload shows preview before confirmation", async ({ page }) => {
  await page.route("**/api/v2/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({
        json: {
          id: "10000000-0000-0000-0000-000000000001",
          email: "import@example.com",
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
    if (path === "/api/v2/accounts") {
      await route.fulfill({
        json: [{ id: accountId, name: "CSV账户" }],
      });
      return;
    }
    if (path === "/api/v2/imports" && request.method() === "GET") {
      await route.fulfill({ json: [] });
      return;
    }
    if (path === "/api/v2/imports" && request.method() === "POST") {
      await route.fulfill({ status: 201, json: preview });
      return;
    }
    if (path.endsWith("/confirm")) {
      await route.fulfill({
        json: { ...preview, status: "COMPLETED", imported_rows: 2 },
      });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/imports");
  await page.getByLabel("目标账户").selectOption(accountId);
  await page.getByLabel("成交CSV").setInputFiles({
    name: "trades.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("证券代码,买卖方向\n000001.SZ,买入\n"),
  });
  await page.getByRole("button", { name: "上传并预检" }).click();
  await expect(page.getByText("有效 2")).toBeVisible();
  await expect(page.getByText(/确认后仅有效行入账/)).toBeVisible();
  await page.getByRole("button", { name: "确认导入" }).click();
  await expect(page.getByText("已完成，共入账 2 笔成交。")).toBeVisible();
});
