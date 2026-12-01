"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CheckField, FieldShell, SELECT, TextField } from "@/components/form-parts";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { useAgents } from "@/lib/api/agents-queries";
import { ApiError } from "@/lib/api/client";
import { CHANNEL_KINDS, parseOrigins, useChannelKinds, useCreateChannel } from "@/lib/api/channels-queries";
import type { ChannelCreate, ChannelCreated, ChannelKind, ChannelLocale } from "@/lib/api/channels-queries";

const TEXTAREA = "min-h-20 rounded-lg border border-input bg-transparent px-2.5 py-1.5 font-mono text-sm text-foreground dark:bg-input/30";
const LOCALES: ChannelLocale[] = ["en", "tr"];
type Field =
  | "name"
  | "agent_key"
  | "allowed_origins"
  | "greeting"
  | "rate_limit_per_min"
  | "server_url"
  | "bot_token"
  | "callback_base_url";
// 15 codes about one field; anything else goes to the toast with its code. The origin codes of
// a Mattermost address land on the address the admin typed (both use the origin rules).
const FIELD_OF: Record<string, Field> = {
  channel_name_taken: "name",
  agent_not_found: "agent_key",
  external_agent_not_runnable: "agent_key",
  channel_origins_required: "allowed_origins",
  channel_origin_invalid: "allowed_origins",
  channel_origin_http_refused: "allowed_origins",
  channel_origins_too_many: "allowed_origins",
};

// Add a channel: the web widget (15-1) or Mattermost (15-2); Slack and Teams are listed, disabled
// with the reason. A widget's answer carries its signing key once; the parent shows it.
export function ChannelForm({ projectId, onCreated, onCancel }: { projectId: string; onCreated: (created: ChannelCreated) => void; onCancel: () => void }) {
  const t = useTranslations("Channels");
  const report = useReportError();
  const kinds = useChannelKinds();
  const agents = useAgents(projectId);
  const create = useCreateChannel(projectId);
  const [kind, setKind] = useState<ChannelKind>("widget");
  const [name, setName] = useState("");
  const [agentKey, setAgentKey] = useState("");
  const [origins, setOrigins] = useState("");
  const [greeting, setGreeting] = useState("");
  const [limit, setLimit] = useState("60");
  const [serverUrl, setServerUrl] = useState("");
  const [botToken, setBotToken] = useState("");
  const [callbackUrl, setCallbackUrl] = useState(typeof window === "undefined" ? "" : window.location.origin);
  const [language, setLanguage] = useState<ChannelLocale>("en");
  // 15-2 r2 MAJOR-3: off by default; only directory accounts are matched unless the admin says so.
  const [trustEmail, setTrustEmail] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const info = new Map((kinds.data ?? []).map((k) => [k.kind, k]));
  const runnable = (agents.data ?? []).filter((a) => a.kind !== "external");
  const mattermost = kind === "mattermost";

  function reason(k: ChannelKind): string | null {
    const known = info.get(k);
    if (!known) return null;
    if (!known.available) return t("kindProfileOff");
    if (!known.creatable) return t("kindLater");
    return null;
  }

  function fieldOf(code: string): Field | undefined {
    const field = FIELD_OF[code];
    // A Mattermost channel has no origins list: an origin code is about its addresses.
    if (mattermost && field === "allowed_origins") return "server_url";
    return field;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const local: Partial<Record<Field, string>> = {};
    if (!name.trim()) local.name = t("required");
    if (!agentKey) local.agent_key = t("required");
    const list = parseOrigins(origins);
    if (!mattermost && list.length === 0) local.allowed_origins = t("errors.channel_origins_required");
    if (mattermost) {
      if (!serverUrl.trim()) local.server_url = t("required");
      if (!botToken.trim()) local.bot_token = t("required");
      if (!callbackUrl.trim()) local.callback_base_url = t("required");
    }
    const rate = Number(limit);
    if (!Number.isInteger(rate) || rate < 1 || rate > 6000) local.rate_limit_per_min = t("rateRange");
    setErrors(local);
    if (Object.keys(local).length) return;
    // The language field is shown for Mattermost only; a widget writes no platform lines.
    const common = { kind, name: name.trim(), agent_key: agentKey, rate_limit_per_min: rate, locale: mattermost ? language : "en" } as const;
    const body: ChannelCreate = mattermost
      ? { ...common, server_url: serverUrl.trim(), bot_token: botToken.trim(), callback_base_url: callbackUrl.trim(), trust_email_accounts: trustEmail }
      : { ...common, allowed_origins: list, greeting: greeting.trim() || null };
    try {
      const created = await create.mutateAsync(body);
      onCreated(created);
    } catch (error) {
      const field = error instanceof ApiError ? fieldOf(error.code) : undefined;
      if (error instanceof ApiError && field) {
        setErrors({ [field]: t(`errors.${error.code as keyof typeof FIELD_OF & "channel_name_taken"}`) });
      } else {
        report(error);
      }
    }
  }

  return (
    <form className="flex max-w-2xl flex-col gap-4 rounded-lg border p-4" onSubmit={submit} noValidate data-testid="channel-form">
      <FieldShell id="channel-kind" label={t("kind")} hint={reason(kind) ?? undefined}>
        {(a11y) => (
          <select {...a11y} className={SELECT} value={kind} onChange={(e) => setKind(e.target.value as ChannelKind)} data-testid="channel-kind">
            {CHANNEL_KINDS.map((k) => (
              <option key={k} value={k} disabled={reason(k) !== null} data-testid={`channel-kind-${k}`}>
                {reason(k) ? `${t(`kinds.${k}`)} (${reason(k)})` : t(`kinds.${k}`)}
              </option>
            ))}
          </select>
        )}
      </FieldShell>
      <TextField id="channel-name" label={t("name")} value={name} onChange={setName} error={errors.name} />
      <FieldShell id="channel-agent" label={t("agent")} hint={t("agentHint")} error={errors.agent_key}>
        {(a11y) => (
          <select {...a11y} className={SELECT} value={agentKey} onChange={(e) => setAgentKey(e.target.value)} data-testid="channel-agent">
            <option value="">{t("choose")}</option>
            {runnable.map((a) => (
              <option key={a.key} value={a.key}>
                {a.name}
              </option>
            ))}
          </select>
        )}
      </FieldShell>
      {mattermost ? (
        <>
          <TextField id="channel-server" label={t("serverUrl")} hint={t("serverUrlHint")} value={serverUrl} onChange={setServerUrl} error={errors.server_url} />
          <TextField id="channel-bot-token" type="password" label={t("botToken")} hint={t("botTokenHint")} value={botToken} onChange={setBotToken} error={errors.bot_token} />
          <TextField id="channel-callback" label={t("callbackUrl")} hint={t("callbackUrlHint")} value={callbackUrl} onChange={setCallbackUrl} error={errors.callback_base_url} />
          <FieldShell id="channel-locale" label={t("language")} hint={t("languageHint")}>
            {(a11y) => (
              <select {...a11y} className={SELECT} value={language} onChange={(e) => setLanguage(e.target.value as ChannelLocale)} data-testid="channel-locale">
                {LOCALES.map((l) => (
                  <option key={l} value={l}>
                    {t(`languages.${l}`)}
                  </option>
                ))}
              </select>
            )}
          </FieldShell>
          <div className="flex flex-col gap-1">
            <CheckField id="channel-trust-email" label={t("trustEmail")} checked={trustEmail} onChange={setTrustEmail} />
            <p className="text-xs text-muted-foreground">{t("trustEmailHint")}</p>
          </div>
        </>
      ) : (
        <>
          <FieldShell id="channel-origins" label={t("origins")} hint={t("originsHint")} error={errors.allowed_origins}>
            {(a11y) => <textarea {...a11y} className={TEXTAREA} value={origins} onChange={(e) => setOrigins(e.target.value)} data-testid="channel-origins" />}
          </FieldShell>
          <FieldShell id="channel-greeting" label={t("greeting")} hint={t("greetingHint")}>
            {(a11y) => <textarea {...a11y} className={TEXTAREA} maxLength={500} value={greeting} onChange={(e) => setGreeting(e.target.value)} data-testid="channel-greeting" />}
          </FieldShell>
        </>
      )}
      <TextField id="channel-rate" type="number" label={t("rateLimit")} hint={t("rateHint")} value={limit} onChange={setLimit} error={errors.rate_limit_per_min} />
      <div className="flex gap-2">
        <Button type="submit" disabled={create.isPending || reason(kind) !== null} data-testid="channel-submit">
          {t("create")}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
