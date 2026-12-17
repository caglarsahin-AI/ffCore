"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { z } from "zod";

import { CheckField, FieldShell, SELECT, TextField } from "@/components/form-parts";
import { useAccess } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { ApiError } from "@/lib/api/client";
import {
  DEFAULT_PARALLEL_DOCUMENTS,
  DEFAULT_PRUNE_MAX_RATIO,
  MAX_PARALLEL_DOCUMENTS,
  INTERNET_KINDS,
  SOURCE_KINDS,
  useCreateDataSource,
  useUpdateDataSource,
} from "@/lib/api/data-sources-queries";
import type { DataSource, SourceKind } from "@/lib/api/data-sources-queries";
import { errorMessageKey } from "@/lib/api/errors";
import { useKnowledgeBases } from "@/lib/api/knowledge-queries";

// Same rule as the 16 contract (DataSourceCreate.key).
const KEY = /^[a-z0-9][a-z0-9-]{1,62}$/;
const SCHEDULE_KINDS = ["manual", "minutes", "hourly", "daily", "weekly", "monthly"] as const;
// Same background as the inputs (ui/input: transparent on the card, input tint in dark), r2 NOTE-3.
const TEXTAREA = "min-h-20 rounded-lg border border-input bg-transparent px-2.5 py-1.5 font-mono text-sm text-foreground dark:bg-input/30";
// 16-5: the only intervals the API takes ({"kind":"minutes","every":...}).
const EVERY = [5, 10, 15, 30] as const;
type ScheduleKind = (typeof SCHEDULE_KINDS)[number];
// Settings entered one value per line.
type ListKey = "include_globs" | "exclude_globs" | "space_keys" | "site_ids" | "drive_names" | "folder_paths";
type Deployment = "server" | "cloud";
type Field = "key" | "name" | "kb_id" | "config" | "secret" | "schedule" | "every" | "minute" | "day" | "at" | "prune_max_ratio" | "text_filter" | "parallel_documents";
// FOLLOWUP-263: the named text filter (19); "" is none.
type TextFilter = "" | "pii_regex" | "pii_ner";
type Errors = Partial<Record<Field, string>>;
// 16-4: how a Server / Data Center source signs in; an explicit choice, never guessed from what was typed.
type SignIn = "token" | "basic";
type Secrets = { token: string; username: string; password: string; email: string; api_token: string; tenant_id: string; client_id: string; client_secret: string };
const EMPTY_SECRETS: Secrets = { token: "", username: "", password: "", email: "", api_token: "", tenant_id: "", client_id: "", client_secret: "" };

// 16 codes about one field; anything else (source_kind_unavailable, 403 ...) goes to the toast.
const FIELD_OF: Record<string, Field> = {
  data_source_key_taken: "key",
  config_invalid: "config",
  secret_required: "secret",
  secret_invalid: "secret",
  secret_unexpected: "secret",
  schedule_invalid: "schedule",
  prsim_requires_ner: "text_filter",
  text_filter_locked: "text_filter",
};

// `schedule_invalid` names its field first ("schedule.at: …", r2 MINOR-2): the error goes under
// that control; a refusal about the schedule as a whole stays under "Schedule".
function fieldOf(error: ApiError): Field | undefined {
  const field = FIELD_OF[error.code];
  if (field !== "schedule") return field;
  if (error.message.startsWith("schedule.at:")) return "at";
  if (error.message.startsWith("schedule.every:")) return "every";
  if (error.message.startsWith("schedule.minute:")) return "minute";
  if (error.message.startsWith("schedule.day:")) return "day";
  return field;
}

// One value per line (folder paths, globs, space keys, site ids); empty lines are dropped,
// nothing else is changed: the API validates and names the bad value (config_invalid).
const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
const text = (value: unknown) => (Array.isArray(value) ? value.join("\n") : "");
const str = (value: unknown) => (typeof value === "string" ? value : "");

type Values = {
  key: string;
  name: string;
  kb_id: string;
  kind: SourceKind;
  deployment: Deployment;
  signIn: SignIn;
  // fs
  root: string;
  include_globs: string;
  exclude_globs: string;
  // confluence / jira
  base_url: string;
  space_keys: string;
  jql: string;
  attachments_enabled: boolean;
  // sharepoint
  site_ids: string;
  drive_names: string;
  folder_paths: string;
  // all
  scheduleKind: ScheduleKind;
  every: string; // minutes: one of EVERY
  minute: string;
  at: string;
  weekday: string;
  day: string; // monthly: 1-28
  sync_mode: "full" | "delta";
  prune_max_ratio: string; // empty: the installation default
  text_filter: TextFilter;
  parallel_documents: string; // 320b: 1..8
};

// Stored credentials come back masked ({"<field>": "***"}): their field names tell the method.
const storedSignIn = (source?: DataSource): SignIn => (source?.secret && "password" in source.secret ? "basic" : "token");

function initial(source?: DataSource): Values {
  const c = source?.config ?? {};
  const s = source?.schedule;
  return {
    key: source?.key ?? "",
    name: source?.name ?? "",
    kb_id: source?.kb_id ?? "",
    kind: source?.kind ?? "confluence",
    deployment: source?.deployment ?? "server",
    signIn: storedSignIn(source),
    root: str(c.root),
    include_globs: text(c.include_globs),
    exclude_globs: text(c.exclude_globs),
    base_url: str(c.base_url),
    space_keys: text(c.space_keys),
    jql: str(c.jql),
    attachments_enabled: c.attachments_enabled !== false,
    site_ids: text(c.site_ids),
    drive_names: text(c.drive_names),
    folder_paths: text(c.folder_paths),
    scheduleKind: (s?.kind ?? "daily") as ScheduleKind,
    every: String(s?.every ?? 15),
    minute: String(s?.minute ?? 0),
    at: s?.at ?? "02:00",
    weekday: String(s?.weekday ?? 0),
    day: String(s?.day ?? 1),
    sync_mode: source?.sync_mode ?? "delta",
    prune_max_ratio: source?.prune_max_ratio == null ? "" : String(source.prune_max_ratio),
    text_filter: (source?.text_filter ?? "") as TextFilter,
    parallel_documents: String(source?.parallel_documents ?? DEFAULT_PARALLEL_DOCUMENTS),
  };
}

function configBody(v: Values): Record<string, unknown> {
  switch (v.kind) {
    case "fs":
      // An empty include list is left to the API default (every file, `*`): sent as `[]` it would
      // select no file of the folder (16-3-2 e2e).
      return {
        root: v.root.trim(),
        ...(lines(v.include_globs).length ? { include_globs: lines(v.include_globs) } : {}),
        exclude_globs: lines(v.exclude_globs),
      };
    case "confluence":
      return { base_url: v.base_url.trim(), space_keys: lines(v.space_keys), attachments_enabled: v.attachments_enabled };
    case "jira":
      return { base_url: v.base_url.trim(), jql: v.jql.trim() || null, attachments_enabled: v.attachments_enabled };
    case "sharepoint":
      return {
        site_ids: lines(v.site_ids),
        drive_names: lines(v.drive_names),
        folder_paths: lines(v.folder_paths),
        include_globs: lines(v.include_globs),
        exclude_globs: lines(v.exclude_globs),
      };
  }
}

// Server / Data Center: a personal access token or a user name and password (the user name is
// trimmed, the password is sent as typed); Cloud: e-mail + API token; SharePoint: an app registration (client credentials). A
// network folder has no credentials.
function secretBody(v: Values, s: Secrets): Record<string, string> | null {
  if (v.kind === "fs") return null;
  if (v.kind === "sharepoint") return { tenant_id: s.tenant_id, client_id: s.client_id, client_secret: s.client_secret };
  if (v.deployment === "cloud") return { email: s.email, api_token: s.api_token };
  return v.signIn === "basic" ? { username: s.username.trim(), password: s.password } : { token: s.token };
}

function missingSecret(v: Values, s: Secrets): boolean {
  const body = secretBody(v, s);
  return body !== null && Object.values(body).some((value) => !value.trim());
}

function scheduleBody(v: Values) {
  switch (v.scheduleKind) {
    case "minutes":
      return { kind: "minutes", every: EVERY.find((every) => String(every) === v.every) };
    case "hourly":
      return { kind: "hourly", minute: Number(v.minute) };
    case "daily":
      return { kind: "daily", at: v.at };
    case "weekly":
      return { kind: "weekly", weekday: Number(v.weekday), at: v.at };
    case "monthly":
      return { kind: "monthly", day: Number(v.day), at: v.at };
    default:
      return { kind: "manual" };
  }
}

// Register (create) or change a data source on one page (16-3-2 S3 A). The key, the knowledge base
// and the kind never change; credentials come back masked and are sent only when re-entered.
export function SourceForm({
  projectId,
  source,
  onDone,
}: {
  projectId: string;
  source?: DataSource;
  onDone: (saved?: DataSource) => void;
}) {
  const t = useTranslations("DataSources.form");
  const tKinds = useTranslations("DataSources.kinds");
  const tState = useTranslations("State");
  const tErrors = useTranslations("Errors");
  const { isSuperadmin: superadmin } = useAccess(projectId);
  const kbs = useKnowledgeBases(projectId);
  const create = useCreateDataSource(projectId);
  const update = useUpdateDataSource(projectId);
  const report = useReportError();
  const editing = Boolean(source);
  const [values, setValues] = useState<Values>(() => initial(source));
  const [secrets, setSecrets] = useState<Secrets>(EMPTY_SECRETS);
  const [secretChanged, setSecretChanged] = useState(!editing);
  const [errors, setErrors] = useState<Errors>({});
  const set = (patch: Partial<Values>) => setValues((current) => ({ ...current, ...patch }));
  const setSecret = (patch: Partial<Secrets>) => {
    setSecretChanged(true);
    setSecrets((current) => ({ ...current, ...patch }));
  };
  // Another method starts with empty fields and needs new credentials; the stored one is kept again.
  const setSignIn = (signIn: SignIn) => {
    set({ signIn });
    setSecrets(EMPTY_SECRETS);
    setSecretChanged(!editing || signIn !== storedSignIn(source));
    setErrors((current) => ({ ...current, secret: undefined }));
  };
  const atlassian = values.kind === "confluence" || values.kind === "jira";

  const schema = z.object({
    key: editing ? z.string() : z.string().regex(KEY, t("keyInvalid")),
    name: z.string().trim().min(1, t("nameRequired")).max(200),
    kb_id: z.string().min(1, t("kbRequired")),
    prune_max_ratio: z.union([z.literal(""), z.coerce.number().gt(0, t("ratioInvalid")).lte(1, t("ratioInvalid"))]),
    parallel_documents: z.string().regex(/^[1-8]$/, t("parallelDocumentsInvalid")),
  });

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsed = schema.safeParse(values);
    const next: Errors = {};
    if (!parsed.success) {
      for (const [k, v] of Object.entries(z.flattenError(parsed.error).fieldErrors)) next[k as Field] = v?.[0];
    }
    if (secretChanged && missingSecret(values, secrets)) next.secret = t("secretRequired");
    setErrors(next);
    if (!parsed.success || Object.keys(next).length > 0) return;
    const settings = {
      name: parsed.data.name,
      config: configBody(values),
      schedule: scheduleBody(values),
      sync_mode: values.sync_mode,
      prune_max_ratio: values.prune_max_ratio === "" ? null : Number(values.prune_max_ratio),
      // 320b: how a run works, not what it read: it changes also on a source that has read.
      parallel_documents: Number(values.parallel_documents),
    };
    try {
      const saved = source
        ? await update.mutateAsync({
            id: source.id,
            // PATCH: an empty limit clears the stored one (null alone would mean "unchanged").
            body: {
              ...settings,
              clear_prune_max_ratio: values.prune_max_ratio === "",
              // Sent only when changed: the filter is a field that changes what the source reads
              // (its kind's registrar) and is fixed once the source has read anything (text_filter_locked).
              clear_text_filter: values.text_filter === "" && source.text_filter != null,
              ...(values.text_filter !== "" && values.text_filter !== source.text_filter ? { text_filter: values.text_filter } : {}),
              ...(secretChanged ? { secret: secretBody(values, secrets) } : {}),
            },
          })
        : await create.mutateAsync({
            ...settings,
            key: parsed.data.key,
            kb_id: parsed.data.kb_id,
            kind: values.kind,
            deployment: atlassian ? values.deployment : null,
            secret: secretBody(values, secrets),
            text_filter: values.text_filter === "" ? null : values.text_filter,
          });
      toast.success(tState("saved"));
      onDone(saved);
    } catch (error) {
      const field = error instanceof ApiError ? fieldOf(error) : undefined;
      // 16-4 r1: nothing was re-entered, so the address moved to another server; the API asks for the
      // credentials again instead of sending the saved ones there.
      if (error instanceof ApiError && error.code === "secret_required" && !secretChanged) setErrors({ secret: t("secretMoved") });
      else if (error instanceof ApiError && field) setErrors({ [field]: `${tErrors(errorMessageKey(error.code))} ${error.message}` });
      else report(error);
    }
  }

  const pending = create.isPending || update.isPending;
  const listField = (id: ListKey) => (
    <FieldShell id={`ds-${id}`} label={t(id)} hint={t(`${id}Hint`)}>
      {(a11y) => (
        <textarea {...a11y} className={TEXTAREA} value={String(values[id])} onChange={(e) => set({ [id]: e.target.value } as Partial<Values>)} />
      )}
    </FieldShell>
  );

  // 325 (R-325-0001 MAJOR-1): a source that asked pii_ner but is converted with pii_regex
  // (INGEST_NAME_MASKING=false) says so; the locked note follows it.
  const namesOff = source?.text_filter === "pii_ner" && source.effective_text_filter === "pii_regex" && values.text_filter === "pii_ner";
  const textFilterHint = () => {
    const usual = t(`textFilterHints.${values.text_filter || "none"}`);
    const first = namesOff ? t("textFilterNamesOff") : source?.text_filter_locked ? "" : usual;
    return [first, source?.text_filter_locked ? t("textFilterLocked") : ""].filter(Boolean).join(" ");
  };
  return (
    <form
      className="flex flex-col gap-4 rounded-xl border bg-card p-6"
      onSubmit={onSubmit}
      noValidate
      aria-label={editing ? t("edit") : t("add")}
      data-testid="data-source-form"
    >
      <div className="grid gap-4 md:grid-cols-2">
        <TextField id="ds-key" label={t("key")} hint={t("keyHint")} error={errors.key} value={values.key} onChange={(key) => set({ key })} disabled={editing} />
        <TextField id="ds-name" label={t("name")} error={errors.name} value={values.name} onChange={(name) => set({ name })} />
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <FieldShell id="ds-kb" label={t("kb")} hint={t("kbHint")} error={errors.kb_id}>
          {(a11y) => (
            <select {...a11y} className={SELECT} value={values.kb_id} disabled={editing || kbs.isPending} onChange={(e) => set({ kb_id: e.target.value })}>
              <option value="">{t("kbPick")}</option>
              {(kbs.data ?? []).map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))}
            </select>
          )}
        </FieldShell>
        <FieldShell id="ds-kind" label={t("kind")} hint={t(`kindHints.${values.kind}`)}>
          {(a11y) => (
            <select {...a11y} className={SELECT} value={values.kind} disabled={editing} onChange={(e) => set({ kind: e.target.value as SourceKind })}>
              {SOURCE_KINDS.map((kind) => (
                // A network folder is the installation superadmin's (16-1 r1 MAJOR-1); the API refuses it too.
                <option key={kind} value={kind} disabled={kind === "fs" && !superadmin} title={kind === "fs" && !superadmin ? t("fsNeedsSuperadmin") : undefined}>
                  {tKinds(kind)}
                  {(INTERNET_KINDS as readonly string[]).includes(kind) ? "" : ` · ${t("bothProfiles")}`}
                </option>
              ))}
            </select>
          )}
        </FieldShell>
        {atlassian && (
          <FieldShell id="ds-deployment" label={t("deployment")} hint={t(`deploymentHints.${values.deployment}`)}>
            {(a11y) => (
              <select {...a11y} className={SELECT} value={values.deployment} disabled={editing} onChange={(e) => set({ deployment: e.target.value as Deployment })}>
                <option value="server">{t("deployments.server")}</option>
                <option value="cloud">{t("deployments.cloud")}</option>
              </select>
            )}
          </FieldShell>
        )}
      </div>

      <fieldset className="flex flex-col gap-4 rounded-lg border p-4" data-testid="data-source-config">
        <legend className="px-1 text-sm font-medium">{t("config")}</legend>
        {errors.config && (
          <p className="text-sm text-destructive" role="alert">
            {errors.config}
          </p>
        )}
        {values.kind === "fs" && (
          <>
            <TextField id="ds-root" label={t("root")} hint={t("rootHint")} value={values.root} onChange={(root) => set({ root })} />
            <div className="grid gap-4 md:grid-cols-2">
              {listField("include_globs")}
              {listField("exclude_globs")}
            </div>
          </>
        )}
        {atlassian && (
          <TextField id="ds-base-url" label={t("base_url")} hint={t(`base_urlHints.${values.deployment}`)} value={values.base_url} onChange={(base_url) => set({ base_url })} />
        )}
        {values.kind === "confluence" && listField("space_keys")}
        {values.kind === "jira" && <TextField id="ds-jql" label={t("jql")} hint={t("jqlHint")} value={values.jql} onChange={(jql) => set({ jql })} />}
        {atlassian && (
          <CheckField id="ds-attachments" label={t("attachments_enabled")} checked={values.attachments_enabled} onChange={(attachments_enabled) => set({ attachments_enabled })} />
        )}
        {values.kind === "sharepoint" && (
          <div className="grid gap-4 md:grid-cols-2">
            {listField("site_ids")}
            {listField("drive_names")}
            {listField("folder_paths")}
            {listField("include_globs")}
            {listField("exclude_globs")}
          </div>
        )}
      </fieldset>

      {values.kind !== "fs" && (
        <fieldset className="flex flex-col gap-4 rounded-lg border p-4" data-testid="data-source-secret">
          <legend className="px-1 text-sm font-medium">{t("secret")}</legend>
          {errors.secret && (
            <p className="text-sm text-destructive" role="alert">
              {errors.secret}
            </p>
          )}
          {editing && !secretChanged && !errors.secret && (
            <p className="text-sm text-muted-foreground" data-testid="data-source-secret-kept">
              {t("secretKept")}
            </p>
          )}
          {atlassian && values.deployment === "server" && (
            <div className={values.signIn === "basic" ? "grid gap-4 md:grid-cols-3" : "grid gap-4 md:grid-cols-2"}>
              <FieldShell id="ds-sign-in" label={t("signIn")} hint={t(`signInHints.${values.signIn}`)}>
                {(a11y) => (
                  <select {...a11y} className={SELECT} value={values.signIn} onChange={(e) => setSignIn(e.target.value as SignIn)}>
                    <option value="token">{t("signIns.token")}</option>
                    <option value="basic">{t("signIns.basic")}</option>
                  </select>
                )}
              </FieldShell>
              {values.signIn === "token" ? (
                <TextField id="ds-token" type="password" label={t("token")} hint={t("tokenHint")} value={secrets.token} onChange={(token) => setSecret({ token })} />
              ) : (
                <>
                  <TextField id="ds-username" label={t("username")} value={secrets.username} onChange={(username) => setSecret({ username })} />
                  <TextField id="ds-password" type="password" label={t("password")} hint={t("passwordHint")} value={secrets.password} onChange={(password) => setSecret({ password })} />
                </>
              )}
            </div>
          )}
          {atlassian && values.deployment === "cloud" && (
            <div className="grid gap-4 md:grid-cols-2">
              <TextField id="ds-email" label={t("email")} value={secrets.email} onChange={(email) => setSecret({ email })} />
              <TextField id="ds-api-token" type="password" label={t("api_token")} value={secrets.api_token} onChange={(api_token) => setSecret({ api_token })} />
            </div>
          )}
          {values.kind === "sharepoint" && (
            <div className="grid gap-4 md:grid-cols-3">
              <TextField id="ds-tenant" label={t("tenant_id")} value={secrets.tenant_id} onChange={(tenant_id) => setSecret({ tenant_id })} />
              <TextField id="ds-client" label={t("client_id")} value={secrets.client_id} onChange={(client_id) => setSecret({ client_id })} />
              <TextField id="ds-client-secret" type="password" label={t("client_secret")} value={secrets.client_secret} onChange={(client_secret) => setSecret({ client_secret })} />
            </div>
          )}
        </fieldset>
      )}

      <div className="grid gap-4 md:grid-cols-4">
        <FieldShell id="ds-schedule" label={t("schedule")} hint={t("scheduleHint")} error={errors.schedule}>
          {(a11y) => (
            <select {...a11y} className={SELECT} value={values.scheduleKind} onChange={(e) => set({ scheduleKind: e.target.value as ScheduleKind })}>
              {SCHEDULE_KINDS.map((kind) => (
                <option key={kind} value={kind}>
                  {t(`scheduleKinds.${kind}`)}
                </option>
              ))}
            </select>
          )}
        </FieldShell>
        {values.scheduleKind === "minutes" && (
          <FieldShell id="ds-every" label={t("every")} hint={t("everyHint")} error={errors.every}>
            {(a11y) => (
              <select {...a11y} className={SELECT} value={values.every} onChange={(e) => set({ every: e.target.value })}>
                {EVERY.map((every) => (
                  <option key={every} value={String(every)}>
                    {t("everyOption", { every })}
                  </option>
                ))}
              </select>
            )}
          </FieldShell>
        )}
        {values.scheduleKind === "hourly" && (
          <TextField id="ds-minute" type="number" label={t("minute")} error={errors.minute} value={values.minute} onChange={(minute) => set({ minute })} />
        )}
        {values.scheduleKind === "weekly" && (
          <FieldShell id="ds-weekday" label={t("weekday")}>
            {(a11y) => (
              <select {...a11y} className={SELECT} value={values.weekday} onChange={(e) => set({ weekday: e.target.value })}>
                {[0, 1, 2, 3, 4, 5, 6].map((day) => (
                  <option key={day} value={String(day)}>
                    {t("weekdays", { weekday: day })}
                  </option>
                ))}
              </select>
            )}
          </FieldShell>
        )}
        {values.scheduleKind === "monthly" && (
          <FieldShell id="ds-day" label={t("day")} hint={t("dayHint")} error={errors.day}>
            {(a11y) => (
              <Input {...a11y} name="ds-day" type="number" min={1} max={28} step={1} autoComplete="off" value={values.day} onChange={(e) => set({ day: e.target.value })} />
            )}
          </FieldShell>
        )}
        {(values.scheduleKind === "daily" || values.scheduleKind === "weekly" || values.scheduleKind === "monthly") && (
          <TextField id="ds-at" label={t("at")} hint={t("atHint")} error={errors.at} placeholder="02:00" value={values.at} onChange={(at) => set({ at })} />
        )}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <FieldShell id="ds-sync-mode" label={t("sync_mode")} hint={t(`syncModeHints.${values.sync_mode}`)}>
          {(a11y) => (
            <select {...a11y} className={SELECT} value={values.sync_mode} onChange={(e) => set({ sync_mode: e.target.value as "full" | "delta" })}>
              <option value="delta">{t("syncModes.delta")}</option>
              <option value="full">{t("syncModes.full")}</option>
            </select>
          )}
        </FieldShell>
        <TextField
          id="ds-prune-ratio"
          type="number"
          label={t("prune_max_ratio")}
          hint={t("pruneRatioHint", { ratio: DEFAULT_PRUNE_MAX_RATIO })}
          error={errors.prune_max_ratio}
          value={values.prune_max_ratio}
          placeholder={String(DEFAULT_PRUNE_MAX_RATIO)}
          onChange={(prune_max_ratio) => set({ prune_max_ratio })}
        />
        <FieldShell id="ds-parallel-documents" label={t("parallel_documents")} hint={t("parallelDocumentsHint")} error={errors.parallel_documents}>
          {(a11y) => (
            <Input
              {...a11y}
              name="ds-parallel-documents"
              type="number"
              min={1}
              max={MAX_PARALLEL_DOCUMENTS}
              step={1}
              autoComplete="off"
              value={values.parallel_documents}
              onChange={(e) => set({ parallel_documents: e.target.value })}
            />
          )}
        </FieldShell>
        <FieldShell
          id="ds-text-filter"
          label={t("text_filter")}
          hint={textFilterHint()}
          error={errors.text_filter}
        >
          {(a11y) => (
            <select
              {...a11y}
              className={SELECT}
              value={values.text_filter}
              disabled={Boolean(source?.text_filter_locked)}
              onChange={(e) => set({ text_filter: e.target.value as TextFilter })}
            >
              <option value="">{t("textFilters.none")}</option>
              <option value="pii_regex">{t("textFilters.pii_regex")}</option>
              <option value="pii_ner">{t("textFilters.pii_ner")}</option>
            </select>
          )}
        </FieldShell>
      </div>
      <div className="flex gap-2">
        <WriteGate projectId={projectId}>
          <Button type="submit" disabled={pending} data-write="">
            {t("save")}
          </Button>
        </WriteGate>
        <Button type="button" variant="outline" onClick={() => onDone()}>
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
