// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ChannelsPage from "@/app/(console)/channels/page";
import { ChannelsTab } from "@/components/agent-wizard/channels-tab";
import { channelsOfAgent } from "@/lib/api/channels-queries";
import type { Channel } from "@/lib/api/channels-queries";

import { renderGov, stubApi } from "./gov-support";

// 15-2: a Mattermost channel is added with its server, bot token and callback address (no origins,
// no key to copy), its card tests the connection and shows the coded answer, and the agent
// wizard's Channels tab lists only the agent's own channels, read-only.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const C = "/api/v1/projects/p1/channels";
const MID = "5d1f0c2a-8e3b-4c7d-9a1e-2b3c4d5e6f70";

function channel(over: Record<string, unknown> = {}) {
  return {
    id: MID,
    project_id: "p1",
    kind: "mattermost",
    name: "Mattermost",
    status: "active",
    agent_key: "asistan",
    agent_name: "Asistan",
    allowed_origins: [],
    greeting: null,
    rate_limit_per_min: 60,
    unmatched_identities: 0,
    server_url: "https://mm.kurum.local",
    callback_base_url: "https://ffcore.kurum.local",
    locale: "tr",
    trust_email_accounts: false,
    created_by: "u1",
    created_at: "2026-12-01T08:00:00Z",
    updated_at: "2026-12-01T08:00:00Z",
    ...over,
  };
}

const KINDS = {
  items: [
    { kind: "widget", available: true, creatable: true },
    { kind: "mattermost", available: true, creatable: true },
    { kind: "slack", available: true, creatable: false },
    { kind: "teams", available: true, creatable: false },
  ],
};
const AGENTS = { items: [{ id: "a1", key: "asistan", name: "Asistan", kind: "native" }] };

describe("test_15_2_mattermost_form", () => {
  it("adds a Mattermost channel with its addresses and token, and shows no key", async () => {
    const calls = stubApi({
      [`GET ${C}`]: { items: [] },
      "GET /api/v1/channel-kinds": KINDS,
      "GET /api/v1/projects/p1/agents": AGENTS,
      [`POST ${C}`]: { ...channel(), signing_key: "dummy-internal-key" },
    });
    renderGov("admin", "edit", <ChannelsPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("channel-form");
    await waitFor(() => expect((within(form).getByTestId("channel-kind-mattermost") as HTMLOptionElement).disabled).toBe(false));
    expect((within(form).getByTestId("channel-kind-slack") as HTMLOptionElement).disabled).toBe(true);
    fireEvent.change(within(form).getByTestId("channel-kind"), { target: { value: "mattermost" } });
    expect(within(form).queryByTestId("channel-origins")).toBeNull();
    expect(within(form).queryByTestId("channel-greeting")).toBeNull();
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect((await within(form).findAllByText("Required.")).length).toBeGreaterThanOrEqual(3);
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Mattermost" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByLabelText("Mattermost address"), { target: { value: "https://mm.kurum.local" } });
    fireEvent.change(within(form).getByLabelText("Bot access token"), { target: { value: "dummy-bot-token" } });
    fireEvent.change(within(form).getByLabelText("FFCore address for Mattermost"), { target: { value: "https://ffcore.kurum.local" } });
    fireEvent.change(within(form).getByTestId("channel-locale"), { target: { value: "tr" } });
    fireEvent.click(within(form).getByTestId("channel-submit"));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({
      kind: "mattermost",
      name: "Mattermost",
      agent_key: "asistan",
      rate_limit_per_min: 60,
      locale: "tr",
      server_url: "https://mm.kurum.local",
      bot_token: "dummy-bot-token",
      callback_base_url: "https://ffcore.kurum.local",
      trust_email_accounts: false,
    });
    await waitFor(() => expect(screen.queryByTestId("channel-form")).toBeNull());
    expect(screen.queryByTestId("channel-key-once")).toBeNull();
  });

  // 15-2 r2 MAJOR-3: an e-mail/password Mattermost account is matched only when the admin
  // says so, with the risk written next to the box; off by default.
  it("trusts e-mail/password accounts only when the box is ticked", async () => {
    const calls = stubApi({
      [`GET ${C}`]: { items: [] },
      "GET /api/v1/channel-kinds": KINDS,
      "GET /api/v1/projects/p1/agents": AGENTS,
      [`POST ${C}`]: { ...channel({ trust_email_accounts: true }), signing_key: "dummy-internal-key" },
    });
    renderGov("admin", "edit", <ChannelsPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("channel-form");
    await waitFor(() => expect((within(form).getByTestId("channel-kind-mattermost") as HTMLOptionElement).disabled).toBe(false));
    fireEvent.change(within(form).getByTestId("channel-kind"), { target: { value: "mattermost" } });
    const box = within(form).getByLabelText("Accept e-mail/password accounts") as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(within(form).getByText(/can change their e-mail address/)).toBeTruthy();
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "M" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByLabelText("Mattermost address"), { target: { value: "https://mm.kurum.local" } });
    fireEvent.change(within(form).getByLabelText("Bot access token"), { target: { value: "t" } });
    fireEvent.change(within(form).getByLabelText("FFCore address for Mattermost"), { target: { value: "https://ffcore.kurum.local" } });
    fireEvent.click(box);
    fireEvent.click(within(form).getByTestId("channel-submit"));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect((calls.find((c) => c.method === "POST")?.body as Record<string, unknown>).trust_email_accounts).toBe(true);
  });

  it("puts an address refusal on the server field", async () => {
    stubApi({
      [`GET ${C}`]: { items: [] },
      "GET /api/v1/channel-kinds": KINDS,
      "GET /api/v1/projects/p1/agents": AGENTS,
      [`POST ${C}`]: new Response(JSON.stringify({ error: { code: "channel_origin_http_refused", type: "invalid_request_error", message: "x" } }), { status: 422 }),
    });
    renderGov("admin", "edit", <ChannelsPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("channel-form");
    await waitFor(() => expect((within(form).getByTestId("channel-kind-mattermost") as HTMLOptionElement).disabled).toBe(false));
    fireEvent.change(within(form).getByTestId("channel-kind"), { target: { value: "mattermost" } });
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "M" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByLabelText("Mattermost address"), { target: { value: "http://mm.kurum.local" } });
    fireEvent.change(within(form).getByLabelText("Bot access token"), { target: { value: "t" } });
    fireEvent.change(within(form).getByLabelText("FFCore address for Mattermost"), { target: { value: "https://ffcore.kurum.local" } });
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect(await within(form).findByText(/http is allowed only for a host in ALLOWED_INTERNAL_HOSTS/)).toBeTruthy();
  });
});

describe("test_15_2_mattermost_card", () => {
  it("shows the server instead of origins and reports the connection test with its code", async () => {
    const calls = stubApi({
      [`GET ${C}`]: { items: [channel()] },
      "GET /api/v1/channel-kinds": KINDS,
      [`GET ${C}/${MID}/identities`]: { items: [] },
      [`GET ${C}/${MID}/stats`]: { window_hours: 24, runs: 0, failed: 0 },
      [`POST ${C}/${MID}/test`]: { ok: false, code: "mattermost_token_invalid", bot_username: null },
    });
    renderGov("admin", "edit", <ChannelsPage />);
    const card = await screen.findByTestId("channel-Mattermost");
    expect(within(card).getByTestId("channel-server").textContent).toBe("https://mm.kurum.local");
    expect(within(card).getByText("Turkish")).toBeTruthy();
    fireEvent.click(within(card).getByTestId("channel-toggle"));
    expect(within(card).queryByTestId("channel-embed")).toBeNull();
    fireEvent.click(await within(card).findByTestId("channel-test"));
    expect((await within(card).findByTestId("channel-test-result")).textContent).toBe("Connection failed (mattermost_token_invalid).");
    expect(calls.some((c) => c.method === "POST" && c.path === `${C}/${MID}/test`)).toBe(true);
  });

  it("keeps the connection test an admin's (disabled for a developer, like the other changes)", async () => {
    stubApi({
      [`GET ${C}`]: { items: [channel()] },
      "GET /api/v1/channel-kinds": KINDS,
      [`GET ${C}/${MID}/identities`]: { items: [] },
      [`GET ${C}/${MID}/stats`]: { window_hours: 24, runs: 0, failed: 0 },
    });
    renderGov("developer", "edit", <ChannelsPage />);
    const card = await screen.findByTestId("channel-Mattermost");
    fireEvent.click(within(card).getByTestId("channel-toggle"));
    await within(card).findByTestId("channel-details");
    expect((within(card).getByTestId("channel-test") as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("test_15_2_wizard_channels_tab", () => {
  it("lists only the agent's channels and links to the Channels screen", async () => {
    stubApi({
      [`GET ${C}`]: {
        items: [
          channel(),
          channel({ id: "w1", kind: "widget", name: "Intranet", status: "disabled", unmatched_identities: 3 }),
          channel({ id: "o1", name: "Other", agent_key: "baska" }),
        ],
      },
    });
    renderGov("analyst", "read", <ChannelsTab projectId="p1" agentKey="asistan" />);
    const list = await screen.findByTestId("agent-channels");
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).getByTestId("agent-channel-Mattermost").textContent).toContain("Mattermost");
    expect(within(list).getByTestId("agent-channel-Intranet").textContent).toContain("Off");
    expect(within(list).queryByTestId("agent-channel-Other")).toBeNull();
    expect(screen.getByTestId("agent-channels-link").getAttribute("href")).toBe("/channels");
  });

  it("says so when the agent answers nowhere", async () => {
    stubApi({ [`GET ${C}`]: { items: [channel({ agent_key: "baska" })] } });
    renderGov("analyst", "read", <ChannelsTab projectId="p1" agentKey="asistan" />);
    expect(await screen.findByText("This agent does not answer in any channel.")).toBeTruthy();
  });

  it("narrows a list by agent key", () => {
    const rows = [channel(), channel({ id: "x", agent_key: null })] as unknown as Channel[];
    expect(channelsOfAgent(rows, "asistan").map((c) => c.id)).toEqual([MID]);
  });
});
