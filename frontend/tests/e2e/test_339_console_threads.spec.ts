import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import { apiCall } from "./api";
import { fixture } from "./fixtures";
import { saveScreenshot } from "./screenshots";
import { THEMES, signIn, useTheme } from "./support";

// FOLLOWUP-339: a writing superadmin sets the converter's thread count on the Installation page,
// sees its source, and returns to the environment's value; a read-only superadmin cannot.
const c = en.Installation.conversion;

test.afterEach(async () => {
  await apiCall("DELETE", "/installation/conversion/threads");
});

for (const theme of THEMES) {
  test(`test_339_console_threads: set and reset ${theme}`, async ({ page }) => {
    await useTheme(page, theme);
    await signIn(page, fixture().superadmin.email);
    await page.goto("/system-status");
    const section = page.getByTestId("installation-conversion");
    const source = section.getByTestId("conversion-threads-source");
    await expect(source).toHaveAttribute("data-source", "environment");
    const input = section.getByLabel(c.edit);
    const environment = Number(await input.inputValue());
    const value = environment === 6 ? 5 : 6;
    await input.fill(String(value));
    await section.getByRole("button", { name: c.save }).click();
    await expect(source).toHaveAttribute("data-source", "console");
    await expect(section.getByTestId("conversion-saved")).toHaveText(c.saved);
    await expect(section.getByTestId("conversion-threads")).toContainText(String(value));
    await saveScreenshot(page, `339-console-threads-${theme}.png`);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
    await section.getByRole("button", { name: c.reset }).click();
    await expect(source).toHaveAttribute("data-source", "environment");
    await expect(input).toHaveValue(String(environment));
  });
}

test("test_339_console_threads: a read-only superadmin only reads", async ({ page }) => {
  await signIn(page, fixture().reader.email);
  await page.goto("/system-status");
  const section = page.getByTestId("installation-conversion");
  await expect(section.getByTestId("conversion-threads-source")).toBeVisible();
  await expect(section.locator("button, input")).toHaveCount(0);
});
