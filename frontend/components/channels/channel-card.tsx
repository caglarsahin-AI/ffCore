"use client";

import { CopyIcon } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { ChannelAdminGate } from "@/components/channels/admin-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import {
  embedSnippet,
  useChannelIdentities,
  useChannelStats,
  useDeleteChannel,
  useRotateChannelKey,
  useTestChannel,
  useUpdateChannel,
} from "@/lib/api/channels-queries";
import type { Channel, ChannelTestResult } from "@/lib/api/channels-queries";

// The signing key, shown once after creation or rotation (never stored by the screen; gone on
// reload), with a copy button.
export function SigningKeyOnce({ value }: { value: string }) {
  const t = useTranslations("Channels");
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-primary bg-muted p-3" role="status" data-testid="channel-key-once">
      <p className="text-sm font-medium">{t("keyOnceTitle")}</p>
      <p className="text-sm text-muted-foreground">{t("keyOnceBody")}</p>
      <div className="flex items-center gap-2">
        <code className="flex-1 overflow-x-auto rounded bg-muted px-2 py-1 font-mono text-sm" data-testid="channel-key-value">
          {value}
        </code>
        <Button type="button" size="sm" variant="outline" onClick={() => void navigator.clipboard?.writeText(value).then(() => toast.success(t("copied")))} aria-label={t("copyKey")}>
          <CopyIcon aria-hidden />
        </Button>
      </div>
    </div>
  );
}

export function ChannelCard({ projectId, channel, onKey }: { projectId: string; channel: Channel; onKey: (key: string) => void }) {
  const t = useTranslations("Channels");
  const format = useFormatter();
  const locale = useLocale();
  const report = useReportError();
  const [open, setOpen] = useState(false);
  const update = useUpdateChannel(projectId);
  const rotate = useRotateChannelKey(projectId);
  const remove = useDeleteChannel(projectId);
  const identities = useChannelIdentities(projectId, channel.id, open);
  const stats = useChannelStats(projectId, channel.id, open);
  const test = useTestChannel(projectId);
  const [tested, setTested] = useState<ChannelTestResult | null>(null);
  const widget = channel.kind === "widget";
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const snippet = embedSnippet(origin, channel.id, locale);
  const active = channel.status === "active";

  return (
    <article className="flex flex-col gap-3 rounded-lg border p-4" data-testid={`channel-${channel.name}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium">{channel.name}</h2>
        <Badge variant="outline">{t(`kinds.${channel.kind}`)}</Badge>
        <Badge variant={active ? "secondary" : "outline"} data-testid="channel-status">
          {t(`statuses.${channel.status}`)}
        </Badge>
        {channel.unmatched_identities > 0 && (
          <Badge variant="destructive" data-testid="channel-unmatched">
            {t("unmatchedCount", { count: channel.unmatched_identities })}
          </Badge>
        )}
        <span className="flex-1" />
        <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(!open)} aria-expanded={open} data-testid="channel-toggle">
          {open ? t("hide") : t("details")}
        </Button>
      </div>
      <dl className="grid gap-1 text-sm sm:grid-cols-[12rem_1fr]">
        <dt className="text-muted-foreground">{t("agent")}</dt>
        <dd>{channel.agent_name ?? t("none")}</dd>
        {widget ? (
          <>
            <dt className="text-muted-foreground">{t("origins")}</dt>
            <dd className="font-mono break-all">{channel.allowed_origins.join(", ")}</dd>
          </>
        ) : (
          <>
            {channel.kind === "mattermost" ? (
              <>
                <dt className="text-muted-foreground">{t("serverUrl")}</dt>
                <dd className="font-mono break-all" data-testid="channel-server">
                  {channel.server_url}
                </dd>
                <dt className="text-muted-foreground">{t("callbackUrl")}</dt>
                <dd className="font-mono break-all">{channel.callback_base_url}</dd>
              </>
            ) : null}
            {channel.kind === "slack" ? (
              <>
                <dt className="text-muted-foreground">{t("teamId")}</dt>
                <dd className="font-mono break-all" data-testid="channel-team">
                  {channel.team_id}
                </dd>
              </>
            ) : null}
            {channel.kind === "teams" ? (
              <>
                <dt className="text-muted-foreground">{t("appId")}</dt>
                <dd className="font-mono break-all" data-testid="channel-app-id">
                  {channel.app_id}
                </dd>
                <dt className="text-muted-foreground">{t("tenantId")}</dt>
                <dd className="font-mono break-all">{channel.tenant_id}</dd>
              </>
            ) : null}
            <dt className="text-muted-foreground">{t("language")}</dt>
            <dd>{t(`languages.${channel.locale ?? "en"}`)}</dd>
          </>
        )}
        <dt className="text-muted-foreground">{t("rateLimit")}</dt>
        <dd>{t("perMinute", { count: channel.rate_limit_per_min })}</dd>
      </dl>
      {open && (
        <div className="flex flex-col gap-4" data-testid="channel-details">
          {widget ? (
            <section className="flex flex-col gap-2">
              <h3 className="text-sm font-medium">{t("embedTitle")}</h3>
              <p className="text-sm text-muted-foreground">{t("embedBody")}</p>
              <pre className="overflow-x-auto rounded bg-muted p-2 font-mono text-xs" data-testid="channel-embed">
                {snippet}
              </pre>
            </section>
          ) : (
            <section className="flex flex-col gap-2">
              <h3 className="text-sm font-medium">{t("connectionTitle")}</h3>
              <p className="text-sm text-muted-foreground">{t("connectionBody")}</p>
              <ChannelAdminGate projectId={projectId}>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="self-start"
                  disabled={test.isPending}
                  onClick={() => void test.mutateAsync(channel.id).then(setTested).catch(report)}
                  data-testid="channel-test"
                >
                  {t("testConnection")}
                </Button>
              </ChannelAdminGate>
              {tested && (
                <p className={tested.ok ? "text-sm" : "text-sm text-destructive"} role="status" data-testid="channel-test-result">
                  {tested.ok ? t("testOk", { bot: tested.bot_username ?? "" }) : t("testFailed", { code: tested.code ?? "" })}
                </p>
              )}
            </section>
          )}
          <section className="flex flex-col gap-1">
            <h3 className="text-sm font-medium">{t("statsTitle")}</h3>
            {stats.data && (
              <p className="text-sm" data-testid="channel-stats">
                {t("stats", { runs: stats.data.runs, failed: stats.data.failed })}
              </p>
            )}
          </section>
          <section className="flex flex-col gap-2">
            <h3 className="text-sm font-medium">{t("identitiesTitle")}</h3>
            {identities.data?.length === 0 && <p className="text-sm text-muted-foreground">{t("identitiesEmpty")}</p>}
            <ul className="flex flex-col gap-1 text-sm" data-testid="channel-identities">
              {(identities.data ?? []).map((i) => (
                <li key={i.id} className="flex flex-wrap gap-2" data-matched={i.user_id ? "yes" : "no"}>
                  <span className="font-mono">{i.email_hint ?? i.id}</span>
                  <span className={i.user_id ? "text-muted-foreground" : "text-destructive"}>{i.user_id ? (i.user_email ?? t("matched")) : t("unmatched")}</span>
                  <span className="text-muted-foreground">{format.dateTime(new Date(i.last_seen_at), { dateStyle: "short", timeStyle: "short" })}</span>
                </li>
              ))}
            </ul>
          </section>
          <div className="flex flex-wrap gap-2">
            <ChannelAdminGate projectId={projectId}>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={update.isPending}
                onClick={() => void update.mutateAsync({ id: channel.id, body: { status: active ? "disabled" : "active" } }).catch(report)}
                data-testid="channel-status-toggle"
              >
                {active ? t("disable") : t("enable")}
              </Button>
            </ChannelAdminGate>
            <ChannelAdminGate projectId={projectId}>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={rotate.isPending}
                onClick={() => {
                  if (!window.confirm(t("rotateConfirm"))) return;
                  // A Mattermost key signs FFCore's own buttons: nothing to copy, so nothing shown.
                  void rotate
                    .mutateAsync(channel.id)
                    .then((r) => (widget ? onKey(r.signing_key) : toast.success(t("rotated"))))
                    .catch(report);
                }}
                data-testid="channel-rotate"
              >
                {t("rotate")}
              </Button>
            </ChannelAdminGate>
            <ChannelAdminGate projectId={projectId}>
              <Button
                type="button"
                variant="destructive"
                size="sm"
                disabled={remove.isPending}
                onClick={() => {
                  if (!window.confirm(t("deleteConfirm", { name: channel.name }))) return;
                  void remove.mutateAsync(channel.id).catch(report);
                }}
                data-testid="channel-delete"
              >
                {t("delete")}
              </Button>
            </ChannelAdminGate>
          </div>
        </div>
      )}
    </article>
  );
}
