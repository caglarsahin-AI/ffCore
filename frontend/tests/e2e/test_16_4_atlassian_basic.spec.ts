import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { apiFetch, uniqueKey } from "./api";
import { fixture } from "./fixtures";
import { createKb } from "./knowledge";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, signIn, useTheme } from "./support";

// 16-4: a Server / Data Center source signs in with a user name and password, registered on the
// screen against the real API. No Confluence is asked: the address does not exist and nothing is
// synced. An http address is refused by the API under the credentials; https is saved, the stored
// method is shown when the source is changed, and the password never comes back.

const PASSWORD = " dummy-not-secret-Şifre ";

async function axe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.map((v) => v.id)).toEqual([]);
}

for (const theme of THEMES) {
  for (const width of [1280, 390]) {
    test(`test_16_4_password_sign_in: ${theme} ${width}`, async ({ page, context, baseURL }) => {
      test.setTimeout(180_000);
      const { alpha, superadmin } = fixture();
      const kb = await createKb(alpha.id, `basic-${theme}-${width}`);
      const key = uniqueKey(`basic-${theme}`).slice(0, 60);
      await page.setViewportSize({ width, height: 844 });
      await useTheme(page, theme);
      await signIn(page, superadmin.email);
      await selectProject(context, baseURL!, alpha.id);

      await page.goto("/data-sources");
      await page.getByTestId("primary-action").click();
      const form = page.getByTestId("data-source-form");
      await form.locator("#ds-key").fill(key);
      await form.locator("#ds-name").fill("Wiki");
      await form.locator("#ds-kb").selectOption(kb.id);
      await form.locator("#ds-base-url").fill("http://wiki.example.test");
      await form.locator("#ds-schedule").selectOption("minutes");
      await expect(form.locator("#ds-every")).toHaveValue("15");
      await form.locator("#ds-every").selectOption("5");
      await form.getByLabel("Sign-in method").selectOption("basic");
      await form.getByLabel("User name").fill("svc-ffcore");
      await form.getByLabel("Password", { exact: true }).fill(PASSWORD);
      await form.getByRole("button", { name: "Save" }).click();
      const credentials = form.getByTestId("data-source-secret");
      await expect(credentials.getByRole("alert")).toContainText("https");
      await axe(page);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await saveScreenshot(form, `16-4-form-${theme}-${width}.png`);

      await form.locator("#ds-base-url").fill("https://wiki.example.test");
      await form.getByRole("button", { name: "Save" }).click();
      await expect(form).toBeHidden();
      const listed = await (await apiFetch("GET", `/projects/${alpha.id}/data-sources`)).text();
      const source = (JSON.parse(listed) as { data: { id: string; key: string; secret: unknown; schedule: { kind: string; every?: number } }[] }).data.find((s) => s.key === key);
      expect(source?.secret).toEqual({ username: "***", password: "***" });
      expect(source?.schedule).toMatchObject({ kind: "minutes", every: 5 });
      expect(listed).not.toContain(PASSWORD.trim());
      await expect(page.getByTestId(`data-source-${key}`)).toContainText("Every 5 minutes");

      // 16-5: a refused sign-in stops the schedule. Only the answer is changed: no source is asked.
      await page.route(`**/data-sources`, async (route) => {
        const answer = await route.fetch();
        if (!(answer.headers()["content-type"] ?? "").includes("json")) return route.fulfill({ response: answer });
        const body = (await answer.json()) as { data?: { schedule_stopped: string | null }[] };
        for (const row of body.data ?? []) row.schedule_stopped = "source_auth_failed";
        return route.fulfill({ response: answer, json: body });
      });
      await page.reload();
      await expect(page.getByTestId("schedule-stopped").first()).toBeVisible();
      await axe(page);
      await saveScreenshot(page, `16-5-stopped-${theme}-${width}.png`);
      await page.unrouteAll({ behavior: "wait" });

      await page.goto(`/data-sources/${source?.id}`);
      await page.getByTestId("data-source-edit").click();
      await expect(page.getByLabel("Sign-in method")).toHaveValue("basic");
      await expect(page.getByTestId("data-source-secret-kept")).toBeVisible();
      await expect(page.getByLabel("Password", { exact: true })).toHaveValue("");
    });
  }
}
