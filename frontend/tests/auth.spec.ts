import { expect, test } from "@playwright/test";

test("unauthenticated visitor is sent to login", async ({ page }) => {
  await page.goto("/today");
  await expect(page).toHaveURL(/\/auth\/login$/);
  await expect(page.getByRole("heading", { name: "欢迎回来" })).toBeVisible();
});

