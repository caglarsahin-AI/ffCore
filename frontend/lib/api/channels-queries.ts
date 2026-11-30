"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema-15";

// Channels (15 contract, types generated from backend/openapi/15.yaml). Developers read them;
// adding, changing, rotating the signing key and deleting are a project admin's. The signing key
// is in the creation and rotation answers only.
type S = components["schemas"];
export type Channel = S["ChannelOut"];
export type ChannelCreated = S["ChannelCreated"];
export type ChannelCreate = S["ChannelCreate"];
export type ChannelUpdate = S["ChannelUpdate"];
export type ChannelKindInfo = S["ChannelKindOut"];
export type ChannelKind = Channel["kind"];
export type ChannelIdentity = S["ChannelIdentityOut"];
export type ChannelStats = S["ChannelStats"];
export type ChannelTestResult = S["ChannelTestResult"];
export type ChannelLocale = S["ChannelLocale"];
export type WidgetEmbed = S["WidgetEmbed"];
export type WidgetSession = S["WidgetSession"];

export const CHANNEL_KINDS = ["widget", "mattermost", "slack", "teams"] as const satisfies readonly ChannelKind[];

const base = (projectId: string) => `/api/v1/projects/${projectId}/channels`;

export const channelKeys = {
  list: (projectId: string) => ["projects", projectId, "channels"] as const,
  identities: (projectId: string, id: string) => ["projects", projectId, "channels", id, "identities"] as const,
  stats: (projectId: string, id: string) => ["projects", projectId, "channels", id, "stats"] as const,
  kinds: ["channel-kinds"] as const,
};

export function useChannels(projectId: string) {
  return useQuery({
    queryKey: channelKeys.list(projectId),
    queryFn: () => api<S["ChannelList"]>("GET", base(projectId)).then((r) => r.items),
  });
}

export function useChannelKinds() {
  return useQuery({
    queryKey: channelKeys.kinds,
    queryFn: () => api<S["ChannelKindList"]>("GET", "/api/v1/channel-kinds").then((r) => r.items),
  });
}

export function useChannelIdentities(projectId: string, id: string, enabled: boolean) {
  return useQuery({
    queryKey: channelKeys.identities(projectId, id),
    enabled,
    queryFn: () => api<S["ChannelIdentityList"]>("GET", `${base(projectId)}/${id}/identities`).then((r) => r.items),
  });
}

export function useChannelStats(projectId: string, id: string, enabled: boolean) {
  return useQuery({
    queryKey: channelKeys.stats(projectId, id),
    enabled,
    queryFn: () => api<ChannelStats>("GET", `${base(projectId)}/${id}/stats`),
  });
}

function useChannelMutation<A, R>(projectId: string, call: (args: A) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: () => void client.invalidateQueries({ queryKey: channelKeys.list(projectId) }),
  });
}

export function useCreateChannel(projectId: string) {
  return useChannelMutation(projectId, (body: ChannelCreate) => api<ChannelCreated>("POST", base(projectId), body));
}

export function useUpdateChannel(projectId: string) {
  return useChannelMutation(projectId, ({ id, body }: { id: string; body: ChannelUpdate }) => api<Channel>("PATCH", `${base(projectId)}/${id}`, body));
}

export function useRotateChannelKey(projectId: string) {
  return useChannelMutation(projectId, (id: string) => api<ChannelCreated>("POST", `${base(projectId)}/${id}/rotate-key`));
}

// 15-2: a Mattermost channel's server and bot token, checked on demand (an answer, not an error).
export function useTestChannel(projectId: string) {
  return useMutation({
    mutationFn: (id: string) => api<ChannelTestResult>("POST", `${base(projectId)}/${id}/test`),
  });
}

// The channels an agent answers in (the agent wizard's Channels tab, 15-2): the same list query,
// narrowed to the agent's bindings.
export function channelsOfAgent(channels: Channel[], agentKey: string): Channel[] {
  return channels.filter((c) => c.agent_key === agentKey);
}

export function useAgentChannels(projectId: string, agentKey: string) {
  return useQuery({
    queryKey: channelKeys.list(projectId),
    queryFn: () => api<S["ChannelList"]>("GET", base(projectId)).then((r) => r.items),
    select: (items: Channel[]) => channelsOfAgent(items, agentKey),
  });
}

export function useDeleteChannel(projectId: string) {
  return useChannelMutation(projectId, (id: string) => api<void>("DELETE", `${base(projectId)}/${id}`));
}

// The tag an intranet page carries (the FFCore origin is the console's own).
export function embedSnippet(origin: string, channelId: string, lang: string): string {
  return [
    `<script src="${origin}/widget/ffcore-widget.js" data-channel="${channelId}" data-lang="${lang}" async></script>`,
    "<script>",
    "  window.FFCoreWidget = {",
    '    getToken: () => fetch("/ffcore-widget-token", { credentials: "include" }).then((r) => r.text()),',
    "  };",
    "</script>",
  ].join("\n");
}

// Allowed origins typed one per line or comma separated; empty entries dropped (the API decides).
export function parseOrigins(text: string): string[] {
  return text
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean);
}
