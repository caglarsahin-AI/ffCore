"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FieldShell, SELECT, TextField } from "@/components/form-parts";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { useAgents } from "@/lib/api/agents-queries";
import { ApiError } from "@/lib/api/client";
import { CHANNEL_KINDS, parseOrigins, useChannelKinds, useCreateChannel } from "@/lib/api/channels-queries";
import type { ChannelCreated, ChannelKind } from "@/lib/api/channels-queries";

const TEXTAREA = "min-h-20 rounded-lg border border-input bg-transparent px-2.5 py-1.5 font-mono text-sm text-foreground dark:bg-input/30";
type Field = "name" | "agent_key" | "allowed_origins" | "greeting" | "rate_limit_per_min";
// 15 codes about one field; anything else goes to the toast with its code.
const FIELD_OF: Record<string, Field> = {
  channel_name_taken: "name",
  agent_not_found: "agent_key",
  external_agent_not_runnable: "agent_key",
  channel_origins_required: "allowed_origins",
  channel_origin_invalid: "allowed_origins",
  channel_origin_http_refused: "allowed_origins",
  channel_origins_too_many: "allowed_origins",
};

// Add a channel (15-1: the widget; the other kinds are listed, disabled with the reason). The
// answer carries the signing key once; the parent shows it.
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
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const info = new Map((kinds.data ?? []).map((k) => [k.kind, k]));
  const runnable = (agents.data ?? []).filter((a) => a.kind !== "external");

  function reason(k: ChannelKind): string | null {
    const known = info.get(k);
    if (!known) return null;
    if (!known.available) return t("kindProfileOff");
    if (!known.creatable) return t("kindLater");
    return null;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const local: Partial<Record<Field, string>> = {};
    if (!name.trim()) local.name = t("required");
    if (!agentKey) local.agent_key = t("required");
    const list = parseOrigins(origins);
    if (list.length === 0) local.allowed_origins = t("errors.channel_origins_required");
    const rate = Number(limit);
    if (!Number.isInteger(rate) || rate < 1 || rate > 6000) local.rate_limit_per_min = t("rateRange");
    setErrors(local);
    if (Object.keys(local).length) return;
    try {
      const created = await create.mutateAsync({
        kind,
        name: name.trim(),
        agent_key: agentKey,
        allowed_origins: list,
        greeting: greeting.trim() || null,
        rate_limit_per_min: rate,
      });
      onCreated(created);
    } catch (error) {
      if (error instanceof ApiError && FIELD_OF[error.code]) {
        setErrors({ [FIELD_OF[error.code]]: t(`errors.${error.code as keyof typeof FIELD_OF & "channel_name_taken"}`) });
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
      <FieldShell id="channel-origins" label={t("origins")} hint={t("originsHint")} error={errors.allowed_origins}>
        {(a11y) => <textarea {...a11y} className={TEXTAREA} value={origins} onChange={(e) => setOrigins(e.target.value)} data-testid="channel-origins" />}
      </FieldShell>
      <FieldShell id="channel-greeting" label={t("greeting")} hint={t("greetingHint")}>
        {(a11y) => <textarea {...a11y} className={TEXTAREA} maxLength={500} value={greeting} onChange={(e) => setGreeting(e.target.value)} data-testid="channel-greeting" />}
      </FieldShell>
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
