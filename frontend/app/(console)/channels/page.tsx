"use client";

import { PlusIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ChannelCard, SigningKeyOnce } from "@/components/channels/channel-card";
import { ChannelForm } from "@/components/channels/channel-form";
import { ChannelAdminGate } from "@/components/channels/admin-gate";
import { ListState, Screen } from "@/components/screen";
import { useSession } from "@/components/session-provider";
import { StatusPage } from "@/components/status-page";
import { Button } from "@/components/ui/button";
import { useChannels } from "@/lib/api/channels-queries";

// Channels (15): the web widget (15-1) and Mattermost (15-2); Slack and Teams 15-3, llmaas only.
// Developers read the list; adding, turning off, rotating the key and deleting are a project
// admin's. A widget's signing key is shown once, right after it is made (a Mattermost channel's
// key signs FFCore's own buttons and is never shown).
export default function ChannelsPage() {
  const { projectId } = useSession();
  if (!projectId) return <StatusPage kind="selectProject" />;
  return <ChannelList key={projectId} projectId={projectId} />;
}

function ChannelList({ projectId }: { projectId: string }) {
  const t = useTranslations("Channels");
  const channels = useChannels(projectId);
  const [adding, setAdding] = useState(false);
  const [key, setKey] = useState<string | null>(null);

  const action = (
    <ChannelAdminGate projectId={projectId}>
      <Button onClick={() => setAdding(true)} disabled={adding} data-testid="primary-action" data-write="">
        <PlusIcon />
        {t("add")}
      </Button>
    </ChannelAdminGate>
  );

  return (
    <Screen title={t("title")} description={t("description")} action={action}>
      {key && <SigningKeyOnce value={key} />}
      {adding && (
        <ChannelForm
          projectId={projectId}
          onCancel={() => setAdding(false)}
          onCreated={(created) => {
            setAdding(false);
            if (created.kind === "widget") setKey(created.signing_key);
          }}
        />
      )}
      <ListState query={channels} empty={{ title: t("emptyTitle"), body: t("emptyBody") }}>
        {(rows) => (
          <div className="flex flex-col gap-3" data-testid="channel-list">
            {rows.map((channel) => (
              <ChannelCard key={channel.id} projectId={projectId} channel={channel} onKey={setKey} />
            ))}
          </div>
        )}
      </ListState>
    </Screen>
  );
}
