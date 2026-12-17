import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import tr from "../../messages/tr.json";
import { createProvider } from "./api";
import { fixture } from "./fixtures";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, setLocale, signIn, useTheme } from "./support";

// 10-7: the Installation page and the store in use on Providers, against the real stack.
const TEXT = { en, tr } as const;

for (const locale of ["en", "tr"] as const) {
  for (const theme of THEMES) {
    test(`test_10_7_installation: page ${locale} ${theme}`, async ({ page, context, baseURL }) => {
      const t = TEXT[locale];
      await useTheme(page, theme);
      await signIn(page, fixture().superadmin.email);
      await setLocale(context, baseURL!, locale);
      await page.goto("/system-status");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.Nav.items.systemStatus);
      await expect(page.getByTestId("nav-systemStatus")).toContainText(t.Nav.items.systemStatus);
      const store = page.getByTestId("installation-store");
      await expect(store).toContainText("PostgreSQL (pgvector)");
      await expect(store.getByTestId("store-status")).toHaveAttribute("data-status", "ok");
      // Read from the running services of this stack, equal to the tested versions.
      for (const name of ["postgres", "pgvector", "redis", "litellm"]) {
        await expect(page.getByTestId(`version-${name}`)).toHaveAttribute("data-state", "same");
      }
      await expect(page.getByTestId("version-qdrant")).toHaveCount(0);
      await expect(page.getByTestId("stand-ins")).toHaveText(t.Installation.standIns);
      const suffix = locale === "en" ? theme : `${locale}-${theme}`;
      await saveScreenshot(page, `10-7-installation-${suffix}.png`);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
    });
  }
}

for (const theme of THEMES) {
  test(`test_10_7_installation: providers show the store in use ${theme}`, async ({ page, context, baseURL }) => {
    const old = await createProvider("old-vector", { driver: "pgvector", domains: ["vector"], config: {} });
    await useTheme(page, theme);
    await signIn(page, fixture().superadmin.email);
    await selectProject(context, baseURL!, fixture().alpha.id);
    await page.goto("/providers");
    const inUse = page.getByTestId("vector-store-in-use");
    await expect(inUse).toContainText("PostgreSQL (pgvector)");
    await expect(inUse.getByTestId("store-status")).toHaveAttribute("data-status", "ok");
    const row = page.getByTestId(`provider-${old.key}`);
    await expect(row).toContainText(en.Providers.vectorNoEffect);
    await saveScreenshot(page, `10-7-providers-${theme}.png`);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
    page.once("dialog", (dialog) => dialog.accept());
    await row.getByRole("button", { name: en.Providers.deactivate }).click();
    await expect(row).toContainText(en.Providers.inactive);
    await inUse.getByRole("link").click();
    await expect(page).toHaveURL(/\/system-status$/);
  });
}
