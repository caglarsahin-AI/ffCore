import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { apiCall, uniqueKey } from "./api";
import { fixture } from "./fixtures";
import { createKb } from "./knowledge";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, signIn, useTheme } from "./support";

// 10-6: the source page while a large run works. The source and the document state's answer are
// the real API's; a run of thousands of items is put into the answers (no source is asked).

const COUNTS = { items: 4295, indexed: 1210, skipped: 26, failed: 4, timeout: 0, in_progress: 3045, not_loaded: 10 };

for (const theme of THEMES) {
  for (const width of [1280, 390]) {
    test(`test_10_6_running_source: ${theme} ${width}`, async ({ page, context, baseURL }) => {
      const { alpha, superadmin } = fixture();
      const kb = await createKb(alpha.id, `progress-${theme}-${width}`);
      const sources = `/projects/${alpha.id}/data-sources`;
      const source = await apiCall<{ id: string }>("POST", sources, {
        key: uniqueKey(`progress-${theme}`).slice(0, 60),
        name: "Wiki",
        kb_id: kb.id,
        kind: "confluence",
        deployment: "server",
        config: { base_url: "https://wiki.example.test" },
        secret: { token: "dummy-not-secret" },
        schedule: { kind: "manual" },
      });
      const real = await apiCall<Record<string, number>>("GET", `${sources}/${source.id}/document-status`);
      expect(Object.keys(real).sort()).toEqual(Object.keys(COUNTS).sort());
      expect(real.items).toBe(0);

      const active = { id: "11111111-1111-4111-8111-111111111111", layer: "silver", mode: "full", status: "running" };
      const run = {
        ...active, data_source_id: source.id, trigger: "manual", requested_by: superadmin.email, force_prune: false, empty: false,
        cancel_requested: false, created_at: "2026-12-16T08:00:00Z", started_at: "2026-12-16T08:00:01Z", ended_at: null,
        total: 4285, listed: 1240, added: 0, updated: 1236, deleted: 0, skipped: 0, reused: 0, unchanged: 0,
        errors: [{ code: "item_timeout", external_id: "page-1", detail: "" }], count_before: null, count_after: null, prune_decision: null, error: null,
      };
      await page.route(`**/data-sources/${source.id}`, async (route) => {
        const answer = await route.fetch();
        if (!(answer.headers()["content-type"] ?? "").includes("json")) return route.fulfill({ response: answer });
        return route.fulfill({ response: answer, json: { ...(await answer.json()), active_run: active, items: 4295 } });
      });
      await page.route(`**/data-sources/${source.id}/runs?*`, (route) => route.fulfill({ json: { data: [run] } }));
      await page.route(`**/data-sources/${source.id}/document-status`, (route) => route.fulfill({ json: COUNTS }));

      await page.setViewportSize({ width, height: 844 });
      await useTheme(page, theme);
      await signIn(page, superadmin.email);
      await selectProject(context, baseURL!, alpha.id);
      await page.goto(`/data-sources/${source.id}`);
      await expect(page.getByTestId("active-run-done")).toHaveText("1,240 of 4,285 items done (28%)");
      await expect(page.getByTestId("source-documents-failed")).toHaveText("4");
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await saveScreenshot(page, `10-6-progress-${theme}-${width}.png`);
      await page.unrouteAll({ behavior: "wait" });
    });
  }
}
