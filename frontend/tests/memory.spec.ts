import { expect, test } from "@playwright/test";

test("investment memory records, edits and archives a stock timeline note", async ({ page }) => {
  const instrumentId = "23099b1a-7dba-4fe6-b357-54b8e4475a00";
  const instrument = { id: instrumentId, exchange: "SSE", symbol: "600036", canonical_code: "600036.SH", name: "招商银行", security_type: "STOCK", board: "MAIN", status: "LISTED", currency: "CNY", lot_size: 100, price_tick: "0.01", is_st: false, listed_on: "2002-04-09", delisted_on: null, source: "TEST", source_updated_at: null };
  let version = 1;
  let archived = false;
  let body = "银行息差企稳可能比市场预期更早";

  await page.route("**/api/v2/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (path === "/api/v2/auth/me") { await route.fulfill({ json: { id: "user-1", email: "investor@example.com", is_admin: false, created_at: new Date().toISOString() } }); return; }
    if (path === "/api/v2/notifications/summary") { await route.fulfill({ json: { unread_count: 0 } }); return; }
    if (path === "/api/v2/dossiers") { await route.fulfill({ json: { held_count: 1, other_count: 0, next_cursor: null, items: [{ instrument, is_held: true, memory_note_count: archived ? 0 : 1, last_activity_at: "2026-08-12T09:30:00Z" }] } }); return; }
    if (path === `/api/v2/stocks/${instrumentId}/memory-notes` && route.request().method() === "POST") {
      body = (route.request().postDataJSON() as { body: string }).body;
      archived = false;
      await route.fulfill({ status: 201, json: {} }); return;
    }
    if (path === "/api/v2/timeline") {
      const includeArchived = url.searchParams.get("include_archived") === "true";
      const items = archived && !includeArchived ? [] : [{ id: "timeline-1", instrument_id: instrumentId, cycle_id: null, source_type: "MEMORY_NOTE", source_id: "note-1", occurred_at: "2026-08-12T09:30:00Z", title: body, summary: body, source_label: "手写记录", note_kind: "IDEA", tags: ["息差"], editable: true, version, archived }];
      await route.fulfill({ json: { next_cursor: null, items } }); return;
    }
    if (path === "/api/v2/memory-notes/note-1" && route.request().method() === "PUT") {
      body = (route.request().postDataJSON() as { body: string }).body;
      version += 1;
      await route.fulfill({ json: {} }); return;
    }
    if (path === "/api/v2/memory-notes/note-1/archive") { archived = true; await route.fulfill({ json: {} }); return; }
    if (path === "/api/v2/memory-notes/note-1/versions") { await route.fulfill({ json: [{ id: "version-2", note_id: "note-1", version_no: version, kind: "IDEA", title: body, body, tags: ["息差"], occurred_at: "2026-08-12T09:30:00Z", created_at: "2026-08-12T10:00:00Z" }, { id: "version-1", note_id: "note-1", version_no: 1, kind: "IDEA", title: "初始想法", body: "初始想法", tags: [], occurred_at: "2026-08-12T09:00:00Z", created_at: "2026-08-12T09:00:00Z" }] }); return; }
    await route.fulfill({ status: 404, json: { detail: "not mocked" } });
  });

  await page.goto("/tools/memory");
  await expect(page.getByRole("heading", { name: "先选择一只股票" })).toBeVisible();
  if (await page.getByRole("button", { name: /招商银行/ }).count()) {
    await page.getByRole("button", { name: /招商银行/ }).click();
  } else {
    await page.goto(`/tools/memory?instrument_id=${instrumentId}`);
  }
  await expect(page.getByRole("heading", { name: "招商银行", level: 2 })).toBeVisible();
  const editor = page.getByPlaceholder(/写下此刻的想法/);
  await editor.fill("利率下行阶段，负债成本下降是否足以抵消资产端压力？");
  await editor.press("Control+Enter");
  await expect(page.getByRole("heading", { name: "利率下行阶段，负债成本下降是否足以抵消资产端压力？" })).toBeVisible();
  await page.getByRole("button", { name: "编辑" }).click();
  await page.getByRole("dialog", { name: "编辑手写记录" }).getByLabel("正文").fill("需要继续核对存款重定价速度");
  await page.getByRole("button", { name: "保存新版本" }).click();
  await expect(page.getByRole("heading", { name: "需要继续核对存款重定价速度" })).toBeVisible();
  await page.getByRole("button", { name: /v2 历史/ }).click();
  await expect(page.getByRole("dialog", { name: "修改历史" })).toContainText("初始想法");
  await page.getByRole("button", { name: "关闭版本历史" }).click();
  await page.getByRole("button", { name: "编辑" }).click();
  await page.getByRole("button", { name: "归档" }).click();
  await expect(page.getByText("这只股票还没有时间线记录")).toBeVisible();
  await page.getByLabel("显示归档").check();
  await expect(page.getByText("已归档")).toBeVisible();
});
