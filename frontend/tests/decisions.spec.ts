import { expect, test } from "@playwright/test";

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

test("authenticated user can autosave a judgment draft", async ({ page }) => {
  let savedBody: Record<string, unknown> | null = null;
  await page.route("**/api/v2/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v2/auth/me") {
      await route.fulfill({
        json: {
          id: "10000000-0000-0000-0000-000000000001",
          email: "playwright@example.com",
          is_admin: false,
          created_at: new Date().toISOString(),
        },
      });
      return;
    }
    if (path === `/api/v2/stocks/${instrumentId}`) {
      await route.fulfill({ json: instrument });
      return;
    }
    if (
      path === `/api/v2/stocks/${instrumentId}/judgment` &&
      request.method() === "GET"
    ) {
      await route.fulfill({ json: null });
      return;
    }
    if (
      path === `/api/v2/stocks/${instrumentId}/judgment/draft` &&
      request.method() === "PUT"
    ) {
      savedBody = request.postDataJSON() as Record<string, unknown>;
      await route.fulfill({
        json: {
          id: "30000000-0000-0000-0000-000000000001",
          instrument_id: instrumentId,
          ...savedBody,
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

  await page.goto(`/tools/stocks/${instrumentId}?tab=judgment`);
  await expect(page.getByRole("heading", { name: "贵州茅台" })).toBeVisible();
  await page.getByPlaceholder(/竞争优势仍然存在/).fill("等待安全边际");
  await page.getByLabel("信心等级").selectOption("4");
  await page.getByLabel("下次复核时间").fill("2027-01-01T12:00");

  await expect(page.getByText("已自动保存")).toBeVisible({ timeout: 3000 });
  expect(savedBody?.next_review_at).toContain("2027-01-01");
  await expect(
    page.getByText("只有主动发布后才成为不可修改的正式版本"),
  ).toBeVisible();
});
