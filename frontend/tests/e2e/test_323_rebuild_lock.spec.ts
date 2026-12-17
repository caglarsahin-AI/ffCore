import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import tr from "../../messages/tr.json";
import { fixture } from "./fixtures";
import { PDF, createKb, openKb, uploadViaApi, waitFinal } from "./knowledge";
import { THEMES, selectProject, setLocale, signIn } from "./support";

// FOLLOWUP-323: while a rebuild of the knowledge base is open the button is closed, says why and
// offers a cancel; in both languages and themes. The open rebuild is the real record of a
// finished one, shown as running (the e2e worker finishes one document in seconds).

test("test_323_rebuild_lock: the button says why it is closed, in both languages and themes", async ({ page, context, baseURL }) => {
  test.setTimeout(240_000);
  const { alpha, superadmin } = fixture();
  const kb = await createKb(alpha.id, "rebuild-lock");
  const document = await uploadViaApi(alpha.id, kb.id, PDF);
  await waitFinal(alpha.id, kb.id, document.filename);
  await signIn(page, superadmin.email);
  await selectProject(context, baseURL!, alpha.id);
  await openKb(page, kb);
  await page.getByTestId("reindex-button").click();
  const status = page.getByTestId("reindex-status");
  await expect(status.getByRole("status")).toHaveText(en.Documents.rebuild.states.completed, { timeout: 120_000 });
  await expect(page.getByTestId("reindex-button")).toBeEnabled();
  await expect(page.getByTestId("reindex-cancel")).toHaveCount(0);

  await page.route(`**/api/v1/projects/*/knowledge-bases/${kb.id}`, async (route) => {
    const answer = await route.fetch();
    if (route.request().method() !== "GET") return route.fulfill({ response: answer });
    const body = (await answer.json()) as { last_reindex: Record<string, unknown> };
    Object.assign(body.last_reindex, { status: "running", finished_at: null, updated_at: new Date().toISOString(), locked: true });
    return route.fulfill({ response: answer, json: body });
  });
  for (const [locale, messages] of [["en", en], ["tr", tr]] as const) {
    await setLocale(context, baseURL!, locale);
    for (const theme of THEMES) {
      await page.evaluate((value) => window.localStorage.setItem("theme", value), theme);
      await page.reload();
      await expect(status.getByRole("status")).toHaveText(messages.Documents.rebuild.states.running);
      await expect(page.getByTestId("reindex-button")).toBeDisabled();
      await expect(page.getByTestId("reindex-locked")).toHaveText(messages.Documents.rebuild.locked);
      await expect(page.getByTestId("reindex-cancel")).toHaveText(messages.Documents.rebuild.cancel);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      expect(results.violations.map((v) => v.id)).toEqual([]);
    }
  }
});
