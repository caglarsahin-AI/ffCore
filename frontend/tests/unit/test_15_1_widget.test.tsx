// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ChannelsPage from "@/app/(console)/channels/page";
import { bearerFetch } from "@/components/widget/bearer-fetch";
import { acceptMessage, postToParent, tokenRequester } from "@/components/widget/bridge";
import type { BridgeMessage } from "@/components/widget/bridge";
import { embedSnippet, parseOrigins } from "@/lib/api/channels-queries";
import { canOpen, itemForPath } from "@/lib/navigation";
import { CONSOLE_FRAME_HEADERS, NO_FRAMING, widgetChannelId, widgetFrameAncestors, widgetPathPolicy } from "@/lib/widget-frame";

import { renderGov, stubApi } from "./gov-support";

// 15-1: framing is fail-closed (only /widget/<channel>, only its allowed origins), the iframe
// reads messages from its page's allowed origins only, the bearer goes to same-origin /api/v1
// only, and the Channels screen shows the signing key once and keeps changes an admin's.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const CID = "0b6f3f7e-3c1e-4f0a-9d2b-5a8e7c6d4b21";
const ORIGIN = "https://intranet.kurum.local";
const C = "/api/v1/projects/p1/channels";

function channel(over: Record<string, unknown> = {}) {
  return {
    id: CID,
    project_id: "p1",
    kind: "widget",
    name: "Intranet",
    status: "active",
    agent_key: "asistan",
    agent_name: "Asistan",
    allowed_origins: [ORIGIN],
    greeting: null,
    rate_limit_per_min: 60,
    unmatched_identities: 2,
    created_by: "u1",
    created_at: "2026-11-30T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
    ...over,
  };
}

const KINDS = {
  items: [
    { kind: "widget", available: true, creatable: true },
    { kind: "slack", available: false, creatable: false },
    { kind: "teams", available: false, creatable: false },
    { kind: "mattermost", available: true, creatable: false },
  ],
};

describe("test_15_1_frame_headers", () => {
  it("takes the widget page's frame-ancestors from its active channel only", () => {
    expect(widgetChannelId(`/widget/${CID}`)).toBe(CID);
    expect(widgetChannelId("/widget/ffcore-widget.js")).toBeNull();
    expect(widgetChannelId(`/widget/${CID}/x`)).toBeNull();
    expect(widgetFrameAncestors({ status: "active", allowed_origins: [ORIGIN, "https://b.local:8443"] })).toBe(`frame-ancestors ${ORIGIN} https://b.local:8443`);
    expect(widgetFrameAncestors({ status: "disabled", allowed_origins: [ORIGIN] })).toBe(NO_FRAMING);
    expect(widgetFrameAncestors({ status: "active", allowed_origins: [] })).toBe(NO_FRAMING);
    expect(widgetFrameAncestors({ status: "active", allowed_origins: ["*", "'self'", "https://x.local/path"] })).toBe(NO_FRAMING);
    expect(widgetFrameAncestors(null)).toBe(NO_FRAMING);
  });

  it("refuses framing on /widget/ paths that are no channel page (r1 NOTE-1)", () => {
    expect(widgetPathPolicy(`/widget/${CID}`)).toEqual({ channelId: CID });
    for (const path of ["/widget/abc", `/widget/${CID}/x`, "/widget/", "/widget/ffcore-widget.js"]) {
      expect(widgetPathPolicy(path), path).toEqual({ policy: NO_FRAMING });
    }
  });

  it("refuses framing on every console path except the widget page", () => {
    const [rule] = CONSOLE_FRAME_HEADERS;
    const pattern = new RegExp(`^${rule.source}$`);
    for (const path of ["/", "/agents", "/chat/asistan", "/channels", "/login", "/api/v1/auth/me", "/widgets"]) expect(pattern.test(path), path).toBe(true);
    for (const path of [`/widget/${CID}`, "/widget/ffcore-widget.js"]) expect(pattern.test(path), path).toBe(false);
    expect(rule.headers).toEqual([
      { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
      { key: "X-Frame-Options", value: "DENY" },
    ]);
  });
});

describe("test_15_1_bridge", () => {
  const parent = { postMessage: vi.fn() };

  it("reads only the parent window's messages from an allowed origin", () => {
    const data = { type: "ffcore:visibility", open: true };
    expect(acceptMessage({ origin: ORIGIN, source: parent as never, data }, [ORIGIN], parent)).toEqual(data);
    expect(acceptMessage({ origin: "https://evil.example", source: parent as never, data }, [ORIGIN], parent)).toBeNull();
    expect(acceptMessage({ origin: ORIGIN, source: {} as never, data }, [ORIGIN], parent)).toBeNull();
    expect(acceptMessage({ origin: ORIGIN, source: parent as never, data: { type: "ffcore:other" } }, [ORIGIN], parent)).toBeNull();
  });

  it("posts to each allowed origin by name, never to *", () => {
    const target = { postMessage: vi.fn() };
    postToParent(target, [ORIGIN, "https://b.local"], { type: "ffcore:label", open: "Open chat" });
    expect(target.postMessage.mock.calls.map((c) => c[1])).toEqual([ORIGIN, "https://b.local"]);
  });

  it("asks the page for a token and takes only the answer with its id", async () => {
    const listeners = new Set<(m: BridgeMessage) => void>();
    const target = {
      postMessage: vi.fn((message: { id: string }) => {
        for (const l of [...listeners]) l({ type: "ffcore:token", id: "other", token: "wrong" });
        for (const l of [...listeners]) l({ type: "ffcore:token", id: message.id, token: "intranet-token" });
      }),
    };
    const request = tokenRequester(target, [ORIGIN], (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    });
    await expect(request()).resolves.toBe("intranet-token");
    expect(listeners.size).toBe(0);
  });

  it("fails loud when the page has no token provider or never answers", async () => {
    const listeners = new Set<(m: BridgeMessage) => void>();
    const subscribe = (l: (m: BridgeMessage) => void) => {
      listeners.add(l);
      return () => listeners.delete(l);
    };
    const refusing = { postMessage: vi.fn((m: { id: string }) => [...listeners].forEach((l) => l({ type: "ffcore:token", id: m.id, error: "widget_token_provider_missing" }))) };
    await expect(tokenRequester(refusing, [ORIGIN], subscribe)()).rejects.toThrow("widget_token_provider_missing");
    vi.useFakeTimers();
    const silent = tokenRequester({ postMessage: vi.fn() }, [ORIGIN], subscribe, 1000);
    const pending = expect(silent()).rejects.toThrow("widget_token_timeout");
    vi.advanceTimersByTime(1001);
    await pending;
  });
});

describe("test_15_1_bearer_fetch", () => {
  it("adds the widget session only to same-origin /api/v1 calls", async () => {
    const base = vi.fn(async () => new Response("{}"));
    const wrapped = bearerFetch(base as unknown as typeof fetch, () => "tok", "https://ffcore.kurum.local");
    await wrapped("/api/v1/projects/p1/runs/r1", { method: "GET" });
    await wrapped("https://ffcore.kurum.local/api/v1/x");
    await wrapped("https://elsewhere.example/api/v1/x");
    await wrapped("/widget/ffcore-widget.js");
    const auth = base.mock.calls.map((c) => new Headers((c as unknown as [string, RequestInit | undefined])[1]?.headers).get("authorization"));
    expect(auth).toEqual(["Bearer tok", "Bearer tok", null, null]);
    expect((base.mock.calls[0] as unknown as [string, RequestInit])[1].credentials).toBe("omit");
  });

  it("passes everything through while there is no session", async () => {
    const base = vi.fn(async () => new Response("{}"));
    await bearerFetch(base as unknown as typeof fetch, () => null, "https://ffcore.kurum.local")("/api/v1/x", { method: "POST" });
    expect(new Headers((base.mock.calls[0] as unknown as [string, RequestInit])[1]?.headers).get("authorization")).toBeNull();
  });
});

describe("test_15_1_channels_screen", () => {
  it("opens to developers and up and builds the embed tag from the console origin", () => {
    const entry = itemForPath("/channels");
    expect(entry?.ready).toBe(true);
    expect(canOpen(entry!, "analyst", false)).toBe(false);
    expect(canOpen(entry!, "developer", false)).toBe(true);
    const tag = embedSnippet("https://ffcore.kurum.local", CID, "tr");
    expect(tag).toContain(`src="https://ffcore.kurum.local/widget/ffcore-widget.js"`);
    expect(tag).toContain(`data-channel="${CID}"`);
    expect(parseOrigins(`${ORIGIN}\n, https://b.local ,\n\n`)).toEqual([ORIGIN, "https://b.local"]);
  });

  it("lists channels with unmatched users; adding is an admin's", async () => {
    stubApi({ [`GET ${C}`]: { items: [channel()] } });
    renderGov("developer", "edit", <ChannelsPage />);
    const card = await screen.findByTestId("channel-Intranet");
    expect(within(card).getByTestId("channel-unmatched").textContent).toBe("2 users without an account");
    expect(card.textContent).toContain(ORIGIN);
    const add = screen.getByTestId("primary-action") as HTMLButtonElement;
    expect(add.disabled).toBe(true);
    expect(add.closest("[data-needs-role]")?.getAttribute("title")).toMatch(/Only a project admin/);
  });

  it("creates a widget and shows the signing key once; other kinds stay disabled", async () => {
    const calls = stubApi({
      [`GET ${C}`]: { items: [] },
      "GET /api/v1/channel-kinds": KINDS,
      "GET /api/v1/projects/p1/agents": { items: [{ id: "a1", key: "asistan", name: "Asistan", kind: "native" }] },
      [`POST ${C}`]: { ...channel(), signing_key: "dummy-not-secret-signing-key" },
    });
    renderGov("admin", "edit", <ChannelsPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("channel-form");
    await waitFor(() => expect((within(form).getByTestId("channel-kind-slack") as HTMLOptionElement).disabled).toBe(true));
    expect(within(form).getByTestId("channel-kind-slack").textContent).toContain("not available in this installation's profile");
    expect((within(form).getByTestId("channel-kind-mattermost") as HTMLOptionElement).disabled).toBe(true);
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Intranet" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByTestId("channel-origins"), { target: { value: ORIGIN } });
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect((await screen.findByTestId("channel-key-value")).textContent).toBe("dummy-not-secret-signing-key");
    const post = calls.find((c) => c.method === "POST");
    // 15-2: every create carries the channel's language (a widget's stays the default).
    expect(post?.body).toEqual({ kind: "widget", name: "Intranet", agent_key: "asistan", allowed_origins: [ORIGIN], greeting: null, rate_limit_per_min: 60, locale: "en" });
  });

  it("keeps the form's origin refusals on the field", async () => {
    stubApi({
      [`GET ${C}`]: { items: [] },
      "GET /api/v1/channel-kinds": KINDS,
      "GET /api/v1/projects/p1/agents": { items: [{ id: "a1", key: "asistan", name: "Asistan", kind: "native" }] },
      [`POST ${C}`]: new Response(JSON.stringify({ error: { code: "channel_origin_http_refused", type: "invalid_request_error", message: "x" } }), { status: 422 }),
    });
    renderGov("admin", "edit", <ChannelsPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("channel-form");
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect(await within(form).findByText("Add at least one allowed origin.")).toBeTruthy();
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "B" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByTestId("channel-origins"), { target: { value: "http://intranet.kurum.local" } });
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect(await within(form).findByText(/http is allowed only for a host in ALLOWED_INTERNAL_HOSTS/)).toBeTruthy();
  });
});
