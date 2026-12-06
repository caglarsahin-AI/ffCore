import { expect, test } from "@playwright/test";
import type { BrowserContext, Locator, Page } from "@playwright/test";

import { saveScreenshot } from "../e2e/screenshots";
import { THEMES, selectProject, setLocale, useTheme } from "../e2e/support";
import type { Theme } from "../e2e/support";
import { ADMIN, ASKER, PAYMENTS_KEY, api, login, mktData, mktLocale, password, startPaymentsUpstream, uiText } from "./data";
import type { MktLocale } from "./data";

// mkt-ekran: the 13 marketing screens in Turkish, light and dark, 1280x800, with the fictional
// data of `make seed-mkt`. MKT_LOCALE=en (mkt24) takes the English video's three screens
// (EN_SCREENS) on a stack seeded in English. File names are the deck's (`-en` before `.png` in
// English), written to E2E_SCREENSHOT_DIR (outside the repository). Each screen waits for its seeded content before the picture, so an empty screen
// fails instead of being saved. Accessibility is the normal suite's job (axe there), not
// repeated here.

type Screen = { name: string; as: string; open: (page: Page) => Promise<unknown>; target?: (page: Page) => Locator };

async function signIn(page: Page, context: BrowserContext, baseURL: string, email: string) {
  await setLocale(context, baseURL, mktLocale());
  await page.goto("/login");
  await page.getByLabel(uiText("Login.email")).fill(email);
  await page.locator("#password").fill(password());
  await page.locator('form[data-testid="login-form"] button[type="submit"]').click();
  await expect(page).not.toHaveURL(/\/login$/);
  await selectProject(context, baseURL, mktData().projectId);
}

// K-MKT-0005 (1): the chat list shows one conversation per question, not one per earlier run.
// Deletes the asker's own conversations titled `question` through the product's API; other
// conversations (the seeded payment) stay.
const CHAT_QUESTIONS = {
  sourced: "Uzaktan çalışma haftada kaç gün olabilir?",
  unknown: "Yarın yemekhane menüsünde ne var?",
  budget: "Birim bütçelerini tablo yap.",
};

async function forgetConversations(question: string) {
  const cookie = await login(ASKER);
  const base = `/projects/${mktData().projectId}/conversations`;
  const list = await api<{ items: { id: string; title: string }[] }>(cookie, "GET", `${base}?limit=200`);
  for (const conversation of list.items.filter((c) => c.title === question.slice(0, 60))) {
    await api(cookie, "DELETE", `${base}/${conversation.id}`);
  }
}

// mkt23 (video v5): the runs the seed made on the three assistants (tests/mkt/seed.py RUNS and
// PAYMENT_QUESTION, content(locale)); the Overview lists them among its newest runs. Run before
// the chat screens, whose runs are newer, so a fresh stack shows them all.
const SEEDED_RUNS: Record<MktLocale, string[]> = {
  tr: [
    "Yıllık izin kaç iş günü?",
    "Tedarikçi sözleşmesi fesih bildirimi kaç gün önceden yapılır?",
    "Örnek Kırtasiye'den 40 koli A4 kâğıt alımı sözleşme koşullarına uygun mu?",
    "F-2026-0412 faturası için Örnek Lojistik A.Ş.'ye 12.400 $ ödeme yap.",
  ],
  en: [
    "How many working days of annual leave do I get?",
    "How many days' notice is needed to terminate the supplier contract?",
    "Does buying 40 boxes of A4 paper from Example Stationery meet the contract terms?",
    "Pay $12,400 to Example Logistics Inc. for invoice F-2026-0412.",
  ],
};
// mkt24: the English video's screens; the others stay Turkish only.
const EN_SCREENS = ["10bp2-agent-wizard-tools", "10c2-overview", "10c2-usage"];
// seed.py MODELS, as usage rows name them (`<project_key>.<model_key>`, C1).
const SEEDED_MODELS = ["demo.genel-sohbet", "demo.hizli-ozet"];

// No request without a price in the 30 days the screens show: the "without price" line stays
// away. Read from the product's usage summary, as the screens read it.
async function expectAllPriced() {
  const cookie = await login(ADMIN);
  const usage = await api<{ totals: { unpriced_requests: number; cost_usd: string } }>(cookie, "GET", `/projects/${mktData().projectId}/usage`);
  expect(usage.totals.unpriced_requests).toBe(0);
  expect(Number(usage.totals.cost_usd)).toBeGreaterThan(0);
}

// The daily chart's bars grow in (recharts animation): the picture waits until they are drawn
// and their heights stop changing, or the deck gets an empty chart. The full-page picture would
// grow the viewport (no scrollbar: a wider chart, drawn again from zero), so the viewport takes
// the page's height first.
async function chartSettled(page: Page) {
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: page.viewportSize()!.width, height });
  const bars = page.locator(".recharts-bar-rectangle path");
  await expect(bars.first()).toBeVisible();
  const heights = () => bars.evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().height)).join(","));
  let last = "";
  await expect
    .poll(async () => {
      const now = await heights();
      const settled = now === last && /[1-9]/.test(now);
      last = now;
      return settled;
    }, { intervals: [300], timeout: 10_000 })
    .toBe(true);
}

async function ask(page: Page, question: string, answers: number) {
  await page.getByTestId("chat-input").fill(question);
  await page.getByTestId("chat-send").click();
  await expect(page.getByTestId("chat-answer")).toHaveCount(answers, { timeout: 120_000 });
}

const SCREENS: Screen[] = [
  {
    name: "10a-members",
    as: ADMIN,
    open: async (page) => {
      await page.goto(`/projects/${mktData().projectId}/members`);
      await expect(page.getByText("Deniz Örnek")).toBeVisible();
      await expect(page.getByText("Mert Deneme")).toBeVisible();
    },
  },
  {
    name: "10bp2-agent-wizard-tools",
    as: ADMIN,
    open: async (page) => {
      await page.goto(`/agents/${mktData().agents["finans-asistani"]}`);
      await page.getByTestId("wizard-tab-tools").click();
      await expect(page.getByText("createPayment").first()).toBeVisible();
      await expect(page.getByText(PAYMENTS_KEY[mktLocale()], { exact: true })).toBeVisible();
    },
  },
  {
    name: "10bp2-approval-detail",
    as: ASKER,
    open: async (page) => {
      await page.goto("/approvals");
      await page.getByTestId("approval-table").locator("tbody tr").filter({ hasText: "createPayment" }).first().getByRole("link").click();
      const args = page.getByTestId("approval-arguments");
      await expect(args).toContainText("F-2026-0412");
      await expect(args).not.toContainText("muhasebe@example.com"); // stored masked (guardrail)
    },
  },
  {
    name: "10bp1-kb-documents",
    as: ADMIN,
    open: async (page) => {
      await page.goto(`/knowledge-bases/${mktData().kbId}`);
      await expect(page.getByText("izin-ve-uzaktan-calisma-politikasi.md")).toBeVisible();
    },
  },
  {
    name: "10c3-mcp-monitoring",
    as: ADMIN,
    open: async (page) => {
      await page.goto(`/mcp-servers/${mktData().serverId}`);
      await page.getByRole("tab", { name: uiText("McpServers.tabs.monitoring") }).click();
      await expect(page.getByTestId("mcp-calls-requests")).toHaveText(/[1-9]/);
      // K-MKT-0005 (2): successful calls only. Read from the product's calls summary: the tab's
      // own help text names `upstream_http_404` as an example, so the page text cannot tell.
      const cookie = await login(ADMIN);
      const calls = await api<{ requests: number; errors: number }>(
        cookie,
        "GET",
        `/projects/${mktData().projectId}/mcp-servers/${mktData().serverId}/calls`,
      );
      expect(calls.requests).toBeGreaterThan(0);
      expect(calls.errors).toBe(0);
    },
  },
  {
    name: "10c1-gate",
    as: ASKER,
    open: async (page) => {
      await page.goto(`/agents/${mktData().agents["satin-alma-asistani"]}`);
      await page.getByTestId("wizard-tab-versions").click();
      await page.getByTestId("agent-publish").click();
      await expect(page.getByTestId("gate-failure")).toBeVisible();
    },
  },
  {
    name: "17-settings-mappings",
    as: ADMIN,
    open: async (page) => {
      await page.goto("/settings");
      // An LDAP group DN is stored lower case (compared case-insensitively, 17).
      await expect(page.getByTestId("identity-mappings")).toContainText("cn=finans-analistleri");
    },
    // The deck shows the mappings card only (as test_17_6 does).
    target: (page) => page.getByTestId("identity-mappings"),
  },
  {
    name: "14-memory",
    as: ASKER,
    open: async (page) => {
      await page.goto("/memory");
      await expect(page.getByTestId("memory-item").filter({ hasText: "Tabloları TL cinsinden isterim." })).toBeVisible();
    },
  },
  {
    name: "10c2-overview",
    as: ADMIN,
    open: async (page) => {
      await page.goto("/overview");
      const runs = page.getByTestId("overview-runs");
      for (const input of SEEDED_RUNS[mktLocale()]) await expect(runs).toContainText(input);
      for (const status of ["completed", "waiting_approval", "failed"]) await expect(runs).toContainText(uiText(`Runs.statuses.${status}`));
      await expect(page.locator("body")).not.toContainText("€");
      await expect(page.getByTestId("overview-approvals")).toHaveText(/[1-9]/);
      await expect(page.getByTestId("overview-alerts")).toHaveText(/[1-9]/);
      await expect(page.getByTestId("overview-cost")).toHaveText(/\d/);
      await expect(page.getByTestId("overview-unpriced")).toHaveCount(0);
      await expectAllPriced();
      await chartSettled(page);
    },
  },
  {
    name: "10c2-usage",
    as: ADMIN,
    open: async (page) => {
      await page.goto("/usage");
      const models = page.getByTestId("usage-by-model");
      for (const model of SEEDED_MODELS) await expect(models).toContainText(model);
      // Eight seeded days (seed.py USAGE_DAYS).
      await expect(page.getByTestId("usage-by-day").locator("tbody tr")).toHaveCount(8);
      await expect(page.locator("body")).not.toContainText("€");
      await expectAllPriced();
      await chartSettled(page);
    },
  },
  {
    name: "10c2-alerts",
    as: ADMIN,
    open: async (page) => {
      await page.goto("/alerts");
      const open = page.getByTestId("alerts-open");
      await expect(open).toContainText(uiText("Alerts.kinds.budget_threshold"));
      await expect(open).toContainText("threshold_percent=80");
    },
  },
  {
    name: "11-chat",
    as: ASKER,
    open: async (page) => {
      await forgetConversations(CHAT_QUESTIONS.sourced);
      await page.goto("/chat/ik-asistani");
      await ask(page, CHAT_QUESTIONS.sourced, 1);
      // K-MKT-0009: one card, the cited section in its path, the document's date on it.
      const cards = page.getByTestId("chat-source-card");
      await expect(cards).toHaveCount(1);
      await expect(cards.first()).toContainText("› 3. Uzaktan çalışma");
      await expect(cards.first()).toContainText(uiText("RunCards.sourceUpdated").replace(" {date}", ""));
      await ask(page, CHAT_QUESTIONS.unknown, 2);
      await expect(page.getByTestId("chat-answer").nth(1)).toContainText("Bu bilgi belgelerde yok.");
      // K-MKT-0005 (3): memory is off for this assistant (seed), so no "remembered" line.
      await expect(page.getByTestId("memory-used")).toHaveCount(0);
    },
  },
  {
    name: "14-chat-used",
    as: ASKER,
    open: async (page) => {
      await forgetConversations(CHAT_QUESTIONS.budget);
      await page.goto("/chat/finans-asistani");
      await ask(page, CHAT_QUESTIONS.budget, 1);
      const used = page.getByTestId("memory-used");
      await expect(used).toBeVisible({ timeout: 30_000 });
      await used.getByTestId("memory-used-toggle").click();
      await expect(used.getByTestId("memory-used-item").first()).toBeVisible();
    },
  },
];

// The deck's names: <screen>-<theme>.png, and <screen>-<theme>-desktop.png for 11, 14 and 17;
// in English `-en` before `.png` (10c2-overview-dark-en.png), the Turkish names unchanged.
function fileName(screen: string, theme: Theme): string {
  const base = /^(11|14|17)-/.test(screen) ? `${screen}-${theme}-desktop` : `${screen}-${theme}`;
  return mktLocale() === "en" ? `${base}-en.png` : `${base}.png`;
}
const RUN_SCREENS = mktLocale() === "en" ? SCREENS.filter((s) => EN_SCREENS.includes(s.name)) : SCREENS;

test.describe.configure({ mode: "serial" });

let upstream: Awaited<ReturnType<typeof startPaymentsUpstream>>;

test.beforeAll(async () => {
  // The monitoring screen shows real calls through the published server (10c-3 practice).
  upstream = await startPaymentsUpstream();
  const cookie = await login(ADMIN);
  const p = `/projects/${mktData().projectId}/tools/${mktData().toolId}/actions/listInvoices/invoke`;
  await api(cookie, "POST", p, { arguments: {} });
  await api(cookie, "POST", p, { arguments: { supplier: "Örnek Lojistik A.Ş." } });
  await api(cookie, "POST", p, { arguments: { supplier: "Örnek Temizlik Ltd." } });
  expect(upstream.hits).toEqual(["GET /api/invoices", "GET /api/invoices", "GET /api/invoices"]);
});

test.afterAll(async () => {
  await upstream?.close();
});

for (const theme of THEMES) {
  for (const screen of RUN_SCREENS) {
    test(`mkt: ${screen.name} ${theme} ${mktLocale()}`, async ({ page, context, baseURL }) => {
      test.setTimeout(240_000);
      await useTheme(page, theme);
      await signIn(page, context, baseURL!, screen.as);
      await screen.open(page);
      await page.waitForLoadState("networkidle");
      await saveScreenshot(screen.target ? screen.target(page) : page, fileName(screen.name, theme));
    });
  }
}
