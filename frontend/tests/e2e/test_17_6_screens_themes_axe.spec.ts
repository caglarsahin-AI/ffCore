import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { fixture } from "./fixtures";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, signIn, useTheme } from "./support";

// 17-3: every new screen in both themes, on a desktop and a phone width, WCAG 2 A/AA;
// screenshots for docs/kimlik.md (written only with E2E_SCREENSHOT_DIR).
const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "mobile", width: 390, height: 844 },
] as const;

async function axe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
}

for (const theme of THEMES) {
  for (const viewport of VIEWPORTS) {
    test(`test_17_6_screens_themes_axe: ${theme} ${viewport.name}`, async ({ page, browser, baseURL }) => {
      test.setTimeout(180_000);
      const { superadmin, projectAdmin, alpha, mustChange } = fixture();
      const tag = `${theme}-${viewport.name}`;
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await useTheme(page, theme);

      await page.goto("/login");
      await expect(page.getByTestId("login-oidc")).toBeVisible();
      await axe(page);
      await saveScreenshot(page, `17-login-${tag}.png`);

      await page.goto("/login/callback?error=access_denied&state=e2e-screens");
      await expect(page.getByTestId("login-callback-error")).toBeVisible();
      await axe(page);
      await saveScreenshot(page, `17-callback-error-${tag}.png`);

      await signIn(page, superadmin.email);
      await page.goto("/users");
      await expect(page.getByTestId("users-table")).toBeVisible();
      await axe(page);
      await saveScreenshot(page, `17-users-${tag}.png`);

      await page.goto("/identity");
      await expect(page.getByTestId("provider-oidc")).toBeVisible();
      await axe(page);
      await saveScreenshot(page, `17-identity-${tag}.png`);

      const admin = await browser.newContext({ viewport: { width: viewport.width, height: viewport.height } });
      const adminPage = await admin.newPage();
      await useTheme(adminPage, theme);
      await signIn(adminPage, projectAdmin.email);
      await selectProject(admin, baseURL!, alpha.id);
      await adminPage.goto("/settings");
      await expect(adminPage.getByTestId("identity-mappings")).toBeVisible();
      await axe(adminPage);
      await saveScreenshot(adminPage.getByTestId("identity-mappings"), `17-settings-mappings-${tag}.png`);
      await admin.close();

      const fresh = await browser.newContext({ viewport: { width: viewport.width, height: viewport.height } });
      const forced = await fresh.newPage();
      await useTheme(forced, theme);
      await forced.goto("/login");
      await forced.getByLabel("Email").fill(mustChange.email);
      await forced.locator("#password").fill(mustChange.temporaryPassword);
      await forced.locator('form[data-testid="login-form"] button[type="submit"]').click();
      await expect(forced).toHaveURL(/\/account\/password$/);
      await axe(forced);
      await saveScreenshot(forced, `17-password-${tag}.png`);
      await fresh.close();
    });
  }
}
