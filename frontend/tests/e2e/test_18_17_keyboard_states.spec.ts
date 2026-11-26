import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { PASSWORD, fixture } from "./fixtures";
import { THEMES, signIn, useTheme } from "./support";

// 18-kosu-3 (K-18K3-0001 S3 A): the 17 scenarios only a screen can show (state/pr/17.md
// "Test senaryoları"): #22 the phone-width mapping table scrolls by keyboard, #28 a failed read
// is an error with its code on every 17 screen, #30 the sign-in form works by keyboard alone and
// the focus ring shows in both themes. The backend is real; failures are injected in the browser.

const unavailable = (code: string) => ({
  status: 503,
  contentType: "application/json",
  body: JSON.stringify({ error: { message: `${code} injected`, type: "api_error", code } }),
});

type Focused = { id: string; testid: string | null; type: string | null; inForm: boolean };

async function tabTo(page: Page, matches: (el: Focused) => boolean, limit = 40) {
  for (let i = 0; i < limit; i++) {
    await page.keyboard.press("Tab");
    const el = await page.evaluate(() => {
      const a = document.activeElement as HTMLElement | null;
      return {
        id: a?.id ?? "",
        testid: a?.getAttribute("data-testid") ?? null,
        type: a?.getAttribute("type") ?? null,
        inForm: Boolean(a?.closest("form")),
      };
    });
    if (matches(el)) return;
  }
  throw new Error(`no element reached with Tab in ${limit} presses`);
}

async function focusRingVisible(page: Page): Promise<boolean> {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement;
    const style = getComputedStyle(el);
    const outline = style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0;
    return outline || (style.boxShadow !== "none" && style.boxShadow !== "");
  });
}

test("test_18_17_22_phone_mapping_table_scrolls_by_keyboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, fixture().superadmin.email);
  await page.goto("/identity");
  const table = page.getByTestId("identity-all-mappings").getByTestId("mapping-table");
  await expect(table).toBeVisible();
  const overflow = await table.evaluate((el) => el.scrollWidth - el.clientWidth);
  expect(overflow, "the table does not overflow at phone width; nothing to scroll").toBeGreaterThan(0);
  await tabTo(page, (el) => el.testid === "mapping-table");
  expect(await focusRingVisible(page)).toBe(true);
  await page.keyboard.press("ArrowRight", { delay: 20 });
  await page.keyboard.press("ArrowRight", { delay: 20 });
  await page.keyboard.press("End");
  await expect.poll(() => table.evaluate((el) => el.scrollLeft)).toBeGreaterThan(0);
});

test("test_18_17_28_failed_reads_are_errors_with_their_code", async ({ page }) => {
  await signIn(page, fixture().superadmin.email);
  await page.route(/\/api\/v1\/users(\?.*)?$/, (route) => route.fulfill(unavailable("e2e_users_down")));
  await page.goto("/users");
  const usersError = page.getByTestId("query-error").first();
  await expect(usersError).toBeVisible();
  await usersError.locator("summary").click();
  await expect(usersError).toContainText("e2e_users_down");
  await expect(page.getByTestId("users-table")).toHaveCount(0);

  await page.route(/\/api\/v1\/identity-providers(\?.*)?$/, (route) => route.fulfill(unavailable("e2e_providers_down")));
  await page.route(/\/api\/v1\/identity-mappings(\?.*)?$/, (route) => route.fulfill(unavailable("e2e_mappings_down")));
  await page.goto("/identity");
  const errors = page.getByTestId("query-error");
  await expect(errors).toHaveCount(2);
  for (const [i, code] of ["e2e_providers_down", "e2e_mappings_down"].entries()) {
    await errors.nth(i).locator("summary").click();
    await expect(errors.nth(i)).toContainText(code);
  }
  await expect(page.getByTestId("provider-oidc")).toHaveCount(0);
});

for (const theme of THEMES) {
  test(`test_18_17_30_keyboard_sign_in_and_focus_ring: ${theme}`, async ({ page }) => {
    await useTheme(page, theme);
    await page.goto("/login");
    if (await page.getByTestId("login-show-local").count()) {
      await tabTo(page, (el) => el.testid === "login-show-local");
      await page.keyboard.press("Enter");
    }
    await tabTo(page, (el) => el.id === "email");
    expect(await focusRingVisible(page)).toBe(true);
    await page.keyboard.type(fixture().analyst.email);
    await tabTo(page, (el) => el.id === "password", 5);
    expect(await focusRingVisible(page)).toBe(true);
    await page.keyboard.type(PASSWORD);
    await tabTo(page, (el) => el.type === "submit" && el.inForm, 5);
    expect(await focusRingVisible(page)).toBe(true);
    await page.keyboard.press("Enter");
    await expect(page).not.toHaveURL(/\/login$/);
  });
}
