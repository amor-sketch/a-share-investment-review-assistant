import { expect, test } from "@playwright/test";

const user = {
  id: "10000000-0000-0000-0000-000000000001",
  email: "admin@example.com",
  is_admin: true,
  created_at: new Date().toISOString(),
};

test("admin configures isolated data sources and sees versioned rules", async ({
  page,
}) => {
  let updateBody: Record<string, unknown> | null = null;
  const source = {
    id: "71000000-0000-0000-0000-000000000001",
    provider: "TUSHARE",
    category: "MARKET",
    enabled: false,
    base_url: "https://api.tushare.pro",
    model: null,
    has_secret: false,
    secret_hint: null,
    config: {},
    health: "DISABLED",
    last_checked_at: null,
    last_success_at: null,
    last_error: null,
    version: 1,
    updated_at: new Date().toISOString(),
  };
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/auth/me") {
      await route.fulfill({ json: user });
      return;
    }
    if (path === "/api/v1/admin/data-sources" && request.method() === "GET") {
      await route.fulfill({ json: [source] });
      return;
    }
    if (
      path === `/api/v1/admin/data-sources/${source.id}` &&
      request.method() === "PUT"
    ) {
      updateBody = request.postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        json: {
          ...source,
          ...updateBody,
          has_secret: true,
          secret_hint: "末四位 oken",
          version: 2,
          health: "READY",
        },
      });
      return;
    }
    if (path === "/api/v1/admin/market-sync-jobs") {
      await route.fulfill({ json: [] });
      return;
    }
    if (path === "/api/v1/admin/market-rules") {
      await route.fulfill({
        json: [
          {
            id: "70000000-0000-0000-0000-000000000001",
            exchange: "SSE",
            board: "MAIN",
            security_type: "STOCK",
            risk_warning: false,
            listing_stage: "NORMAL",
            effective_from: "2026-07-06",
            effective_until: null,
            settlement_cycle: 1,
            lot_size: 100,
            price_tick: "0.01",
            price_limit_ratio: "0.10",
            source_url: "https://www.sse.com.cn/",
            version: 2,
          },
        ],
      });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "管理后台" })).toBeVisible();
  await expect(page.getByText(/不能读取或修改用户的判断/)).toBeVisible();
  await page.getByLabel("访问密钥").fill("test-token");
  await page.getByText("启用此数据源").click();
  await page.getByRole("button", { name: "保存配置" }).click();
  await expect.poll(() => updateBody?.enabled).toBe(true);
  expect(updateBody?.secret).toBe("test-token");
  await expect(page.getByText(/当前收录 1 个/)).toBeVisible();
});

test("AI evidence output remains a user-confirmed draft", async ({ page }) => {
  const instrumentId = "20000000-0000-0000-0000-000000000001";
  const instrument = {
    id: instrumentId,
    exchange: "SSE",
    symbol: "600519",
    canonical_code: "600519.SH",
    name: "贵州茅台",
    security_type: "STOCK",
    board: "MAIN",
    status: "LISTED",
    currency: "CNY",
    lot_size: 100,
    price_tick: "0.01",
    is_st: false,
    listed_on: "2001-08-27",
    delisted_on: null,
    source: "TEST",
    source_updated_at: null,
    watchlist: null,
  };
  let generations: Record<string, unknown>[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/auth/me") {
      await route.fulfill({ json: { ...user, is_admin: false } });
      return;
    }
    if (path === `/api/v1/stocks/${instrumentId}`) {
      await route.fulfill({ json: instrument });
      return;
    }
    if (path === `/api/v1/stocks/${instrumentId}/judgment`) {
      await route.fulfill({ json: null });
      return;
    }
    if (path === "/api/v1/ai/generations" && request.method() === "GET") {
      await route.fulfill({ json: generations });
      return;
    }
    if (path === "/api/v1/ai/generations" && request.method() === "POST") {
      generations = [
        {
          id: "72000000-0000-0000-0000-000000000001",
          instrument_id: instrumentId,
          purpose: "EVIDENCE_REVIEW",
          provider: "AI_OPENAI_COMPATIBLE",
          model: "evidence-model",
          model_version: "2026-08",
          knowledge_cutoff: null,
          as_of: new Date().toISOString(),
          output: {
            summary: "收入增长，但现金流仍需核实。",
            evidence_against: ["经营现金流下降"],
            uncertainties: ["下一期数据未知"],
          },
          sources: [],
          citations: [],
          status: "DRAFT",
          confirmed_at: null,
          rejected_at: null,
          created_at: new Date().toISOString(),
        },
      ];
      await route.fulfill({ status: 201, json: generations[0] });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto(`/stocks/${instrumentId}?tab=judgment`);
  await page
    .getByLabel("希望整理的问题")
    .fill("请整理反方证据和不确定性，不要给出买卖建议。");
  await page.getByRole("button", { name: "生成待确认草稿" }).click();
  await expect(page.getByText("收入增长，但现金流仍需核实。")).toBeVisible();
  await expect(page.getByText("等待确认")).toBeVisible();
  await expect(page.getByText(/不会自动写入正式判断/)).toBeVisible();
});
