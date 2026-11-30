"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import { ListState } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { useAgentChannels } from "@/lib/api/channels-queries";

// Where this agent answers outside the console (15-2, K-15-0005 S5): a read-only list of the
// channels bound to it, and the way to the Channels screen where they are added and changed.
// Channels belong to the project, not to an agent version: the tab sits outside the version
// fieldset and saves nothing.
export function ChannelsTab({ projectId, agentKey }: { projectId: string; agentKey: string }) {
  const t = useTranslations("Agents.wizard.channels");
  const tChannels = useTranslations("Channels");
  const channels = useAgentChannels(projectId, agentKey);
  return (
    <div className="flex flex-col gap-4" data-testid="channels-tab">
      <div className="flex flex-col gap-1">
        <h2 className="font-medium">{t("title")}</h2>
        <p className="text-sm text-muted-foreground">{t("intro")}</p>
      </div>
      <ListState query={channels} empty={{ title: t("emptyTitle"), body: t("emptyBody") }}>
        {(rows) => (
          <ul className="flex flex-col gap-2" data-testid="agent-channels">
            {rows.map((channel) => (
              <li key={channel.id} className="flex flex-wrap items-center gap-2 rounded-lg border p-3 text-sm" data-testid={`agent-channel-${channel.name}`}>
                <span className="font-medium">{channel.name}</span>
                <Badge variant="outline">{tChannels(`kinds.${channel.kind}`)}</Badge>
                <Badge variant={channel.status === "active" ? "secondary" : "outline"}>{tChannels(`statuses.${channel.status}`)}</Badge>
                {channel.unmatched_identities > 0 && <Badge variant="destructive">{tChannels("unmatchedCount", { count: channel.unmatched_identities })}</Badge>}
              </li>
            ))}
          </ul>
        )}
      </ListState>
      <Link href="/channels" className="self-start text-sm text-primary underline-offset-4 hover:underline" data-testid="agent-channels-link">
        {t("manage")}
      </Link>
    </div>
  );
}
