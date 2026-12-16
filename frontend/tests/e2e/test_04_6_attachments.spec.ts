import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { fixture } from "./fixtures";
import { PDF, createKb, uploadViaApi } from "./knowledge";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, signIn, useTheme } from "./support";

// 04-6: the document list shows each attachment and why its text is used or not. Attachments come
// from connectors only, so the answer of the document list is extended here; the document itself
// is a real upload (no worker needed: it stays pending).

const gate = (status: string | null, reason: string | null = null) => ({ status, reason });
const ATTACHMENTS = [
  { name: "Ek 1", size: 323584, convert_engine: "email_msg", gate0: gate("ok"), gate2: gate("ok") },
  { name: "Ek 2", size: 90210, convert_engine: null, gate0: gate("skipped", "out_of_scope"), gate2: gate(null) },
  { name: "Ek 3", size: 4096, convert_engine: "plaintext", gate0: gate("ok"), gate2: gate("skipped", "no_prose") },
];

for (const theme of THEMES) {
  for (const width of [1280, 390]) {
    test(`test_04_6_attachments: ${theme} ${width}`, async ({ page, context, baseURL }) => {
      test.setTimeout(180_000);
      const { alpha, superadmin } = fixture();
      const kb = await createKb(alpha.id, `att-${theme}-${width}`);
      await uploadViaApi(alpha.id, kb.id, PDF);
      await page.setViewportSize({ width, height: 844 });
      await useTheme(page, theme);
      await signIn(page, superadmin.email);
      await selectProject(context, baseURL!, alpha.id);
      await page.route("**/documents?*", async (route) => {
        const answer = await route.fetch();
        if (route.request().method() !== "GET") return route.fulfill({ response: answer });
        const body = (await answer.json()) as { data: Record<string, unknown>[] };
        for (const row of body.data) Object.assign(row, { status: "indexed", gate1: gate("ok"), gate2: gate("flagged", "no_prose"), attachments: ATTACHMENTS });
        return route.fulfill({ response: answer, json: body });
      });
      await page.goto(`/knowledge-bases/${kb.id}`);
      const list = page.getByTestId("document-attachments").first();
      await list.locator("summary").click();
      await expect(list.locator("li")).toHaveCount(3);
      await expect(page.getByTestId("weak-body").first()).toBeVisible();
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      expect(results.violations.map((v) => v.id)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await saveScreenshot(page, `04-6-attachments-${theme}-${width}.png`);
    });
  }
}
