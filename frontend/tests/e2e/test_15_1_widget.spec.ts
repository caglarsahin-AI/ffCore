import { createHmac, randomUUID } from "node:crypto";

import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { apiCall, uniqueKey } from "./api";
import { CONTRACT_QUESTION, contractAssistant } from "./chat";
import { fixture } from "./fixtures";
import { saveScreenshot } from "./screenshots";
import { selectProject, signIn } from "./support";

// plan/15 kabul 1 (K-15-0001 karar 5): a question asked in the web widget on an intranet page
// gives the 11 chat's answer and sources; the widget loads nothing from outside the intranet
// page and the FFCore origin (airgap), its page may be framed only by the channel's origin, and
// every other console page by nobody (K-15-0003 S4). The intranet page is served by Playwright
// itself (page.route): no outside network, no real intranet.

const INTRANET = "https://intranet.e2e.test";

function base64url(value: Buffer | string): string {
  return Buffer.from(value).toString("base64").replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
}

// What the kurum's intranet backend does (docs/kanallar.md): HS256 with the channel's key.
function intranetToken(channelId: string, key: string, email: string): string {
  const now = Math.floor(Date.now() / 1000);
  const header = base64url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const claims = base64url(JSON.stringify({ iss: channelId, aud: "ffcore-widget", sub: `intranet-${email}`, email, iat: now, exp: now + 120, jti: randomUUID() }));
  const signature = base64url(createHmac("sha256", key).update(`${header}.${claims}`).digest());
  return `${header}.${claims}.${signature}`;
}

async function intranetPage(page: Page, consoleOrigin: string, channelId: string, lang: string, theme: string) {
  await page.route(`${INTRANET}/**`, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: `<!doctype html><html><head><title>Intranet</title></head><body><main><h1>Intranet</h1></main>
<script>window.FFCoreWidget = { getToken: () => window.signWidgetToken() };</script>
<script src="${consoleOrigin}/widget/ffcore-widget.js" data-channel="${channelId}" data-lang="${lang}" data-theme="${theme}" async></script>
</body></html>`,
    }),
  );
}

test("test_15_1_widget: the widget answers like the chat, inside its origins only", async ({ page, context, baseURL }) => {
  test.setTimeout(360_000);
  const { alpha, analyst } = fixture();
  const consoleOrigin = new URL(baseURL!).origin;
  const { agent, document } = await contractAssistant(alpha.id);
  const created = await apiCall<{ id: string; signing_key: string }>("POST", `/projects/${alpha.id}/channels`, {
    kind: "widget",
    name: uniqueKey("intranet"),
    agent_key: agent.key,
    allowed_origins: [INTRANET],
  });

  // 1. The chat's answer and sources for the question (11).
  await signIn(page, analyst.email);
  await selectProject(context, baseURL!, alpha.id);
  await page.goto(`/chat/${agent.key}`);
  await page.getByTestId("chat-input").fill(CONTRACT_QUESTION);
  await page.getByTestId("chat-send").click();
  await expect(page.getByTestId("chat-answer")).toHaveCount(1, { timeout: 240_000 });
  const chatAnswer = (await page.getByTestId("chat-answer").textContent())?.trim();
  const chatSource = (await page.getByTestId("chat-source-card").first().textContent())?.trim();
  expect(chatSource).toContain(document.filename);

  // 2. The same question in the widget on the intranet page (a fresh page: no console cookie).
  // The intranet page is fulfilled by Playwright, so Chromium puts it in the public address
  // space and its Local Network Access check refuses the loopback FFCore origin of the test
  // stack ("Permission was denied ... `loopback` address space"). A real intranet page and
  // FFCore share the private network and need no grant (docs/kanallar.md); the test grants it.
  const widget = await context.browser()!.newContext({ permissions: ["local-network-access"] });
  const intranet = await widget.newPage();
  const seen = new Set<string>();
  intranet.on("request", (r) => seen.add(new URL(r.url()).origin));
  await intranet.exposeFunction("signWidgetToken", () => intranetToken(created.id, created.signing_key, analyst.email));
  await intranetPage(intranet, consoleOrigin, created.id, "en", "light");
  // A refused frame fails here in 30 s, not at the 6 min test timeout.
  const framed = intranet.waitForResponse((r) => r.url().startsWith(`${consoleOrigin}/widget/${created.id}`), { timeout: 30_000 });
  await intranet.goto(`${INTRANET}/`);
  const frameResponse = await framed;
  expect(frameResponse.headers()["content-security-policy"]).toBe(`frame-ancestors ${INTRANET}`);
  const button = intranet.locator('button[data-ffcore-widget="button"]');
  await expect(button).toHaveAttribute("aria-label", "Open chat");
  await button.click();
  const frame = intranet.frameLocator('iframe[data-ffcore-widget="frame"]');
  await expect(frame.getByTestId("widget-chat")).toBeVisible({ timeout: 60_000 });
  await frame.getByTestId("chat-input").fill(CONTRACT_QUESTION);
  await frame.getByTestId("chat-send").click();
  await expect(frame.getByTestId("chat-answer")).toHaveCount(1, { timeout: 240_000 });
  expect((await frame.getByTestId("chat-answer").textContent())?.trim()).toBe(chatAnswer);
  expect((await frame.getByTestId("chat-source-card").first().textContent())?.trim()).toBe(chatSource);
  await saveScreenshot(intranet, "15-widget-light.png");

  // Airgap: the widget loaded nothing but the intranet page and the FFCore origin.
  expect([...seen].sort()).toEqual([consoleOrigin, INTRANET].sort());

  // r1 MAJOR-1: the widget session cannot open the user's console run (same agent, same user).
  const runs = await apiCall<{ items: { id: string; agent_id: string }[] }>("GET", `/projects/${alpha.id}/runs?channel=chat`);
  const consoleRun = runs.items.find((r) => r.agent_id === agent.id);
  expect(consoleRun).toBeTruthy();
  const exchanged = (await (
    await fetch(`${consoleOrigin}/api/v1/auth/exchange`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ channel_id: created.id, token: intranetToken(created.id, created.signing_key, analyst.email) }),
    })
  ).json()) as { access_token: string };
  const crossed = await fetch(`${consoleOrigin}/api/v1/projects/${alpha.id}/runs/${consoleRun!.id}`, { headers: { authorization: `Bearer ${exchanged.access_token}` } });
  expect(crossed.status).toBe(403);
  expect(((await crossed.json()) as { error: { code: string } }).error.code).toBe("widget_scope");

  // The run is a widget run, counted on the channel.
  const stats = await apiCall<{ runs: number }>("GET", `/projects/${alpha.id}/channels/${created.id}/stats`);
  expect(stats.runs).toBe(1);
  await widget.close();
});

test("test_15_1_widget_frame_refusals: framing is fail-closed", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  const { alpha } = fixture();
  const consoleOrigin = new URL(baseURL!).origin;
  // Every console page refuses framing; the widget page of an unknown channel too.
  for (const path of ["/login", "/favicon.ico"]) {
    const response = await page.request.get(`${consoleOrigin}${path}`, { maxRedirects: 0 });
    expect(response.headers()["content-security-policy"], path).toBe("frame-ancestors 'none'");
    expect(response.headers()["x-frame-options"], path).toBe("DENY");
  }
  const unknown = await page.request.get(`${consoleOrigin}/widget/${randomUUID()}`);
  expect(unknown.headers()["content-security-policy"]).toBe("frame-ancestors 'none'");

  // A turned-off channel's page cannot be framed either, and says it is off.
  const { agent } = await contractAssistant(alpha.id);
  const created = await apiCall<{ id: string }>("POST", `/projects/${alpha.id}/channels`, {
    kind: "widget",
    name: uniqueKey("off"),
    agent_key: agent.key,
    allowed_origins: [INTRANET],
  });
  await apiCall("PATCH", `/projects/${alpha.id}/channels/${created.id}`, { status: "disabled" });
  const off = await page.request.get(`${consoleOrigin}/widget/${created.id}`);
  expect(off.headers()["content-security-policy"]).toBe("frame-ancestors 'none'");
  await page.goto(`/widget/${created.id}`);
  await expect(page.getByTestId("widget-off")).toBeVisible();

  // Outside an iframe the widget refuses to sign in (no page to ask for a token).
  await apiCall("PATCH", `/projects/${alpha.id}/channels/${created.id}`, { status: "active" });
  await page.goto(`/widget/${created.id}?lang=tr&theme=dark`);
  await expect(page.locator("html")).toHaveClass(/dark/);
  await expect(page.getByTestId("widget-status")).toBeVisible();
  await saveScreenshot(page, "15-widget-dark.png");
});
