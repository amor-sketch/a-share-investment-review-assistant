import { expect, test } from "@playwright/test";

test("settings exposes read-only broker and data-rights boundaries", async ({ page }) => {
  const user = {
    id: "10000000-0000-0000-0000-000000000008",
    email: "investor@example.com",
    is_admin: false,
    created_at: new Date().toISOString(),
  };
  const account = {
    id: "40000000-0000-0000-0000-000000000008",
    name: "人民币账户",
    currency: "CNY",
    status: "ACTIVE",
    commission_rate: "0.0003",
    minimum_commission: "5",
    version: 1,
    cash_balance: "100000",
    positions: [],
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };
  let connections: Record<string, unknown>[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/auth/me") {
      await route.fulfill({ json: user });
      return;
    }
    if (path === "/api/v1/accounts") {
      await route.fulfill({ json: [account] });
      return;
    }
    if (path === "/api/v1/broker-connections" && request.method() === "GET") {
      await route.fulfill({ json: connections });
      return;
    }
    if (path === "/api/v1/broker-connections" && request.method() === "POST") {
      const body = request.postDataJSON() as Record<string, unknown>;
      connections = [{
        id: "80000000-0000-0000-0000-000000000008",
        account_id: account.id,
        provider: "GENERIC_READ_ONLY",
        display_name: body.display_name,
        base_url: body.base_url,
        credential_hint: "…oken",
        status: "DISCONNECTED",
        last_checked_at: null,
        last_synced_at: null,
        last_error: null,
        version: 1,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }];
      await route.fulfill({ status: 201, json: connections[0] });
      return;
    }
    if (path === "/api/v1/notifications/summary") {
      await route.fulfill({ json: { unread_count: 0 } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/settings/profile");
  await expect(page.getByRole("heading", { name: "个人设置" })).toBeVisible();
  await expect(page.getByText(/没有下单、撤单或资金划转接口/)).toBeVisible();
  await page.getByLabel("目标账户").selectOption(account.id);
  await page.getByLabel("连接名称").fill("我的券商账单");
  await page.getByLabel("服务地址").fill("https://broker.example.com/");
  await page.getByLabel("只读访问令牌").fill("readonly-token");
  await page.getByRole("button", { name: "保存只读连接" }).click();
  await expect(page.getByText("我的券商账单")).toBeVisible();
  await expect(page.getByRole("link", { name: "导出全部个人数据" })).toHaveAttribute(
    "href",
    "/api/v1/auth/export",
  );
  await expect(page.getByPlaceholder("输入：永久删除我的账户")).toBeVisible();
});
