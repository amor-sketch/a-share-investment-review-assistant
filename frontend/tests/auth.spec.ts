import { expect, test } from "@playwright/test";

test("empty local instance is sent to first-run setup", async ({ page }) => {
  await page.route("**/api/v2/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v2/auth/status") {
      return route.fulfill({
        json: {
          needs_setup: true,
          public_registration_enabled: false,
          deployment_mode: "local",
        },
      });
    }
    return route.fulfill({ status: 401, json: { detail: { message: "请先登录" } } });
  });
  await page.goto("/today");
  await expect(page).toHaveURL(/\/auth\/setup$/);
  await expect(page.getByRole("heading", { name: "初始化你的投律" })).toBeVisible();
});

test("initialized private instance sends visitors to login", async ({ page }) => {
  await page.route("**/api/v2/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v2/auth/status") {
      return route.fulfill({
        json: {
          needs_setup: false,
          public_registration_enabled: false,
          deployment_mode: "local",
        },
      });
    }
    return route.fulfill({ status: 401, json: { detail: { message: "请先登录" } } });
  });
  await page.goto("/today");
  await expect(page).toHaveURL(/\/auth\/login$/);
  await expect(page.getByRole("heading", { name: "欢迎回来" })).toBeVisible();
  await expect(page.getByText("这是一个私人实例")).toBeVisible();
});
