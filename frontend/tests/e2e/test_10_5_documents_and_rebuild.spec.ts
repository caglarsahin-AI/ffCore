import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import en from "../../messages/en.json";
import tr from "../../messages/tr.json";
import { fixture } from "./fixtures";
import { PDF, createKb, openKb, uploadViaApi, waitFinal } from "./knowledge";
import { THEMES, selectProject, setLocale, signIn } from "./support";

// 10-5: the document list in pages, and the state of a rebuild that stays after a reload.

test("test_10_5_documents_in_pages: 21 documents, both page sizes, a delete on the last page", async ({ page, context, baseURL }) => {
  test.setTimeout(240_000);
  const { alpha, superadmin } = fixture();
  const kb = await createKb(alpha.id, "pages");
  const folder = mkdtempSync(join(tmpdir(), "e2e-"));
  for (let i = 1; i <= 21; i++) {
    const path = join(folder, `page-${String(i).padStart(2, "0")}.bin`);
    writeFileSync(path, Buffer.from(Array.from({ length: 4096 }, (_, at) => (at * 7919 + i) % 256)));
    await uploadViaApi(alpha.id, kb.id, path);
  }
  await waitFinal(alpha.id, kb.id, "page-21.bin");
  await signIn(page, superadmin.email);
  await selectProject(context, baseURL!, alpha.id);
  await openKb(page, kb);

  const range = page.getByTestId("documents-range");
  await expect(range).toHaveText("1-20 of 21");
  await page.locator("#documents-per-page").selectOption("50");
  await expect(range).toHaveText("1-21 of 21");
  await page.locator("#documents-per-page").selectOption("20");
  await expect(range).toHaveText("1-20 of 21");
  await page.getByRole("button", { name: en.Documents.next }).click();
  await expect(range).toHaveText("21-21 of 21");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByTestId("document-page-21.bin").getByRole("button", { name: en.Documents.delete }).click();
  await expect(range).toHaveText("1-20 of 20");
});

test("test_10_5_rebuild_status: stays after a reload, in both languages and themes", async ({ page, context, baseURL }) => {
  test.setTimeout(240_000);
  const { alpha, superadmin } = fixture();
  const kb = await createKb(alpha.id, "rebuild");
  const document = await uploadViaApi(alpha.id, kb.id, PDF);
  await waitFinal(alpha.id, kb.id, document.filename);
  await signIn(page, superadmin.email);
  await selectProject(context, baseURL!, alpha.id);
  await openKb(page, kb);
  await expect(page.getByTestId("reindex-status")).toHaveCount(0);

  await page.locator("#reindex-layer").selectOption("gold");
  await page.locator("#reindex-full").check();
  await page.getByTestId("reindex-button").click();
  const status = page.getByTestId("reindex-status");
  await expect(status.getByRole("status")).toHaveText(en.Documents.rebuild.states.completed, { timeout: 120_000 });
  await expect(page.getByTestId("reindex-done")).toHaveText("1 / 1");

  for (const [locale, messages] of [["en", en], ["tr", tr]] as const) {
    await setLocale(context, baseURL!, locale);
    for (const theme of THEMES) {
      await page.evaluate((value) => window.localStorage.setItem("theme", value), theme);
      await page.reload();
      await expect(status.getByRole("status")).toHaveText(messages.Documents.rebuild.states.completed);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      expect(results.violations.map((v) => v.id)).toEqual([]);
    }
  }
});
