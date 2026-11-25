import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { apiCall, uniqueKey } from "./api";
import { fixture } from "./fixtures";
import { createKb } from "./knowledge";
import { saveScreenshot } from "./screenshots";
import { THEMES, selectProject, signIn, useTheme } from "./support";

// 16-3-2: the Data sources screen against the real stack. The test stack's network folder is the
// synthetic fixture tree frontend/tests/e2e/sources (FS_SOURCES_HOST_DIR, K-16-0051): `ornek/`
// holds two folders and a csv Kapı 0 skips. A superadmin registers it on screen, tests and syncs
// it, sees runs, items (the skipped file with its reason) and the reported `folder:` groups, maps
// one and finds the synced documents' source in the knowledge base. Then every screen passes axe
// WCAG 2 A/AA in both themes, on a desktop and a phone width (docs/images/16-3-2-*).

const ROOT = "ornek";
const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "mobile", width: 390, height: 844 },
] as const;

type Source = { id: string; key: string };
type Run = { layer: string; status: string };

async function axe(page: Page, where: string) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.map((v) => `${where} ${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`)).toEqual([]);
}

async function noSideScroll(page: Page, width: number) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
}

// One sync finished, read through the API: raw, then silver (gold runs inside silver; a gold
// run of its own is only an explicit reindex).
async function synced(projectId: string, sourceId: string) {
  await expect(async () => {
    const runs = await apiCall<{ data: Run[] }>("GET", `/projects/${projectId}/data-sources/${sourceId}/runs?limit=10`);
    const done = new Set(runs.data.filter((r) => r.status === "completed").map((r) => r.layer));
    expect(runs.data.filter((r) => r.status === "failed")).toEqual([]);
    expect([...done].sort()).toEqual(["raw", "silver"]);
  }).toPass({ timeout: 180_000, intervals: [2_000] });
}

test.describe.configure({ mode: "serial" });

test("test_16_3_2_1: register, test, sync, items, groups, mapping, KB source column", async ({ page, context, baseURL }) => {
  test.setTimeout(300_000);
  const { alpha, superadmin } = fixture();
  const kb = await createKb(alpha.id, "sources-ui");
  const key = uniqueKey("fs").slice(0, 60);
  await signIn(page, superadmin.email);
  await selectProject(context, baseURL!, alpha.id);

  await page.goto("/data-sources");
  await page.getByTestId("primary-action").click();
  const form = page.getByTestId("data-source-form");
  await form.getByLabel("Key").fill(key);
  await form.getByLabel("Name").fill("E2E policies folder");
  await form.getByLabel("Knowledge base").selectOption(kb.id);
  await form.getByLabel("Kind").selectOption("fs");
  await form.getByLabel("Folder", { exact: true }).fill(ROOT);
  await form.getByLabel("Schedule").selectOption("manual");
  await form.getByLabel("Sync mode").selectOption("full");
  await form.getByRole("button", { name: "Save" }).click();
  const row = page.getByTestId(`data-source-${key}`);
  await expect(row).toContainText("Network folder");
  await expect(row).toContainText("Manual");
  await row.getByRole("link").click();

  await page.getByTestId("data-source-test").click();
  await expect(page.getByTestId("data-source-test-result")).toContainText("Reachable");

  await page.getByTestId("data-source-sync-now").click();
  const sourceId = page.url().split("/").pop()!;
  await synced(alpha.id, sourceId);
  await page.reload();
  const runs = page.getByTestId("data-source-runs");
  await expect(runs.locator('[data-testid="data-source-run-raw"][data-status="completed"]')).toBeVisible();
  await expect(runs.locator('[data-testid="data-source-run-silver"][data-status="completed"]')).toBeVisible();

  await page.getByRole("tab", { name: "Items" }).click();
  await expect(page.getByTestId("data-source-item").first()).toBeVisible();
  await page.getByLabel("Show").selectOption("skipped");
  const skipped = page.getByTestId("data-source-item");
  await expect(skipped).toHaveCount(1);
  await expect(skipped).toContainText("fiyat-tablosu.csv");
  await expect(skipped).toContainText("out_of_scope");

  await page.getByRole("tab", { name: "Permissions" }).click();
  const groups = page.getByTestId("acl-groups");
  await expect(groups).toContainText("folder:/politikalar");
  await expect(page.getByTestId("acl-unmapped")).toBeVisible();
  const politikalar = page.getByTestId("acl-group").filter({ has: page.getByRole("cell", { name: "folder:/politikalar", exact: true }) });
  await politikalar.getByTestId("acl-group-map").click();
  await page.getByTestId("acl-save").click();
  await expect(politikalar).toContainText("Yes");

  await page.goto(`/knowledge-bases/${kb.id}`);
  // A synced document is named `<source key>/<path in the folder>` (16-1 document_filename).
  const doc = page.getByTestId(`document-${key}/politikalar/seyahat.md`);
  await expect(doc.getByTestId("document-source").getByRole("link")).toHaveAttribute("href", `/data-sources/${sourceId}`);
  await expect(doc.getByRole("button", { name: "Delete" })).toBeDisabled();
});

for (const theme of THEMES) {
  for (const viewport of VIEWPORTS) {
    test(`test_16_3_2_2_screens: ${theme} ${viewport.name}`, async ({ page, context, baseURL }) => {
      test.setTimeout(300_000);
      const { alpha, superadmin } = fixture();
      const kb = await createKb(alpha.id, `sources-${theme}-${viewport.name}`);
      const source = await apiCall<Source>("POST", `/projects/${alpha.id}/data-sources`, {
        key: uniqueKey(`fs-${theme}`).slice(0, 60),
        name: "Policies (network folder)",
        kb_id: kb.id,
        kind: "fs",
        config: { root: ROOT },
        schedule: { kind: "daily", at: "02:00" },
        sync_mode: "full",
      });
      await apiCall("POST", `/projects/${alpha.id}/data-sources/${source.id}/sync`, { layer: "raw", mode: "full", force_prune: false });
      await synced(alpha.id, source.id);

      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await useTheme(page, theme);
      await signIn(page, superadmin.email);
      await selectProject(context, baseURL!, alpha.id);

      await page.goto("/data-sources");
      await expect(page.getByTestId(`data-source-${source.key}`)).toBeVisible();
      await axe(page, "list");
      await saveScreenshot(page, `16-3-2-list-${theme}-${viewport.name}.png`);

      await page.getByTestId("primary-action").click();
      await expect(page.getByTestId("data-source-form")).toBeVisible();
      await axe(page, "form");
      if (viewport.name === "desktop") await saveScreenshot(page.getByTestId("data-source-form"), `16-3-2-form-${theme}.png`);

      await page.goto(`/data-sources/${source.id}`);
      await expect(page.getByTestId("data-source-runs")).toBeVisible();
      await axe(page, "runs");
      await noSideScroll(page, viewport.width);
      await saveScreenshot(page, `16-3-2-detail-${theme}-${viewport.name}.png`);

      await page.getByRole("tab", { name: "Items" }).click();
      await expect(page.getByTestId("data-source-item").first()).toBeVisible();
      await axe(page, "items");

      await page.getByRole("tab", { name: "Permissions" }).click();
      await expect(page.getByTestId("acl-groups")).toBeVisible();
      await axe(page, "permissions");
      await saveScreenshot(page, `16-3-2-permissions-${theme}-${viewport.name}.png`);
    });
  }
}
