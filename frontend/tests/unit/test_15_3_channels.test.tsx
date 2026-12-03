// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ChannelsPage from "@/app/(console)/channels/page";

import { renderGov, stubApi } from "./gov-support";

// 15-3: Slack (team id, bot and app-level tokens) and Teams (app id, tenant id, client secret)
// channels are added from the same form; each shows who it answers (no switch relaxes it); in
// airgap both kinds are listed but disabled with the reason; a card shows the workspace or app.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const C = "/api/v1/projects/p1/channels";
const AGENTS = { items: [{ id: "a1", key: "asistan", name: "Asistan", kind: "native" }] };
const LLMAAS = {
  items: [
    { kind: "widget", available: true, creatable: true },
    { kind: "mattermost", available: true, creatable: true },
    { kind: "slack", available: true, creatable: true },
    { kind: "teams", available: true, creatable: true },
  ],
};
const AIRGAP = {
  items: [
    { kind: "widget", available: true, creatable: true },
    { kind: "mattermost", available: true, creatable: true },
    { kind: "slack", available: false, creatable: false },
    { kind: "teams", available: false, creatable: false },
  ],
};

function channel(over: Record<string, unknown> = {}) {
  return {
    id: "7d1f0c2a-8e3b-4c7d-9a1e-2b3c4d5e6f71",
    project_id: "p1",
    kind: "slack",
    name: "Slack",
    status: "active",
    agent_key: "asistan",
    agent_name: "Asistan",
    allowed_origins: [],
    greeting: null,
    rate_limit_per_min: 60,
    unmatched_identities: 0,
    server_url: null,
    callback_base_url: null,
    locale: "en",
    trust_email_accounts: false,
    team_id: "T0KURUM",
    app_id: null,
    tenant_id: null,
    created_by: "u1",
    created_at: "2026-12-02T08:00:00Z",
    updated_at: "2026-12-02T08:00:00Z",
    ...over,
  };
}

async function openForm(kinds: unknown, created: unknown = null) {
  const calls = stubApi({
    [`GET ${C}`]: { items: [] },
    "GET /api/v1/channel-kinds": kinds,
    "GET /api/v1/projects/p1/agents": AGENTS,
    ...(created ? { [`POST ${C}`]: created } : {}),
  });
  renderGov("admin", "edit", <ChannelsPage />);
  fireEvent.click(await screen.findByTestId("primary-action"));
  const form = await screen.findByTestId("channel-form");
  return { calls, form };
}

describe("test_15_3_channels_form", () => {
  it("adds a Slack channel with its workspace and both tokens", async () => {
    const { calls, form } = await openForm(LLMAAS, { ...channel(), signing_key: "dummy-internal-key" });
    await waitFor(() => expect((within(form).getByTestId("channel-kind-slack") as HTMLOptionElement).disabled).toBe(false));
    fireEvent.change(within(form).getByTestId("channel-kind"), { target: { value: "slack" } });
    expect(within(form).queryByTestId("channel-origins")).toBeNull();
    expect(within(form).queryByLabelText("Mattermost address")).toBeNull();
    expect(within(form).queryByLabelText("Accept e-mail/password accounts")).toBeNull();
    expect(within(form).getByTestId("channel-identity-rule").textContent).toContain("Slack confirmed");
    fireEvent.click(within(form).getByTestId("channel-submit"));
    expect((await within(form).findAllByText("Required.")).length).toBeGreaterThanOrEqual(4);
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Slack" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByLabelText("Slack workspace (team id)"), { target: { value: "T0KURUM" } });
    fireEvent.change(within(form).getByLabelText("Bot access token"), { target: { value: "dummy-bot" } });
    fireEvent.change(within(form).getByLabelText("App-level token"), { target: { value: "dummy-app" } });
    expect((within(form).getByLabelText("App-level token") as HTMLInputElement).type).toBe("password");
    fireEvent.click(within(form).getByTestId("channel-submit"));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      kind: "slack",
      name: "Slack",
      agent_key: "asistan",
      rate_limit_per_min: 60,
      locale: "en",
      team_id: "T0KURUM",
      bot_token: "dummy-bot",
      app_token: "dummy-app",
    });
    await waitFor(() => expect(screen.queryByTestId("channel-form")).toBeNull());
    expect(screen.queryByTestId("channel-key-once")).toBeNull();
  });

  it("adds a Teams channel with its app, tenant and secret", async () => {
    const created = { ...channel({ kind: "teams", name: "Teams", team_id: null, app_id: "app-1", tenant_id: "tenant-1" }), signing_key: "dummy-internal-key" };
    const { calls, form } = await openForm(LLMAAS, created);
    await waitFor(() => expect((within(form).getByTestId("channel-kind-teams") as HTMLOptionElement).disabled).toBe(false));
    fireEvent.change(within(form).getByTestId("channel-kind"), { target: { value: "teams" } });
    expect(within(form).getByTestId("channel-identity-rule").textContent).toContain("tenant");
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Teams" } });
    await waitFor(() => expect(within(form).getByTestId("channel-agent").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(form).getByTestId("channel-agent"), { target: { value: "asistan" } });
    fireEvent.change(within(form).getByLabelText("Microsoft app id"), { target: { value: "app-1" } });
    fireEvent.change(within(form).getByLabelText("Microsoft tenant id"), { target: { value: "tenant-1" } });
    fireEvent.change(within(form).getByLabelText("Client secret"), { target: { value: "dummy-secret" } });
    fireEvent.change(within(form).getByTestId("channel-locale"), { target: { value: "tr" } });
    fireEvent.click(within(form).getByTestId("channel-submit"));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      kind: "teams",
      name: "Teams",
      agent_key: "asistan",
      rate_limit_per_min: 60,
      locale: "tr",
      app_id: "app-1",
      tenant_id: "tenant-1",
      app_password: "dummy-secret",
    });
  });

  it("disables Slack and Teams in airgap with the reason", async () => {
    const { form } = await openForm(AIRGAP);
    await waitFor(() => expect((within(form).getByTestId("channel-kind-slack") as HTMLOptionElement).disabled).toBe(true));
    for (const kind of ["slack", "teams"]) {
      const option = within(form).getByTestId(`channel-kind-${kind}`) as HTMLOptionElement;
      expect(option.disabled).toBe(true);
      expect(option.textContent).toContain("not available in this installation's profile");
    }
  });

  it("shows the Slack workspace and the Teams app on their cards", async () => {
    stubApi({
      [`GET ${C}`]: { items: [channel(), channel({ id: "8d1f0c2a-8e3b-4c7d-9a1e-2b3c4d5e6f72", kind: "teams", name: "Teams", team_id: null, app_id: "app-1", tenant_id: "tenant-1" })] },
      "GET /api/v1/channel-kinds": LLMAAS,
      "GET /api/v1/projects/p1/agents": AGENTS,
    });
    renderGov("admin", "edit", <ChannelsPage />);
    expect((await screen.findByTestId("channel-team")).textContent).toBe("T0KURUM");
    expect(screen.getByTestId("channel-app-id").textContent).toBe("app-1");
    expect(screen.queryByTestId("channel-server")).toBeNull();
  });
});
