"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { QueryError } from "@/components/screen";
import { useSession } from "@/components/session-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PRODUCTS, VectorStoreStatus } from "@/components/vector-store-in-use";
import { ApiError } from "@/lib/api/client";
import { errorMessageKey } from "@/lib/api/errors";
import { type ConversionSettings, useInstallation, useResetConvertThreads, useSaveConvertThreads } from "@/lib/api/installation-queries";
import { isUnauthenticated } from "@/lib/login-redirect";

const STATE_VARIANT = { same: "secondary", reported: "secondary", different: "outline", unknown: "outline" } as const;

// The Installation page below the readiness checks (10-7): store in use, versions, models. Read
// only; loaded by the browser on its own, so a slow service never holds the page.
export function InstallationView() {
  const t = useTranslations("Installation");
  const tState = useTranslations("State");
  const query = useInstallation();

  if (query.isError && !isUnauthenticated(query.error)) return <QueryError error={query.error} />;
  if (!query.isSuccess) return <p className="text-muted-foreground">{tState("loading")}</p>;

  const { vector_store: store, components, models, conversion } = query.data;
  const modelRows = [
    { key: "embedding", model: models.embedding },
    { key: "rerank", model: models.rerank },
    { key: "ner", model: models.ner },
  ] as const;
  return (
    <>
      <section className="flex flex-col gap-3" aria-labelledby="installation-store-title" data-testid="installation-store">
        <h2 id="installation-store-title" className="text-lg font-semibold">
          {t("storeTitle")}
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-medium">{PRODUCTS[store.backend]}</span>
          <VectorStoreStatus store={store} />
        </div>
        <p className="text-sm text-muted-foreground">{t("storeScope")}</p>
        <p className="text-sm text-muted-foreground">{t("storeChange")}</p>
      </section>

      <section className="flex flex-col gap-3" aria-labelledby="installation-versions-title">
        <h2 id="installation-versions-title" className="text-lg font-semibold">
          {t("versionsTitle")}
        </h2>
        <p className="text-sm text-muted-foreground">{t("versionsBody")}</p>
        <Table data-testid="versions-table">
          <TableHeader>
            <TableRow>
              <TableHead>{t("component")}</TableHead>
              <TableHead>{t("running")}</TableHead>
              <TableHead>{t("tested")}</TableHead>
              <TableHead>{t("state")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {components.map((row) => (
              <TableRow key={row.component} data-testid={`version-${row.component}`} data-state={row.state}>
                <TableCell className="whitespace-normal">{PRODUCTS[row.component]}</TableCell>
                <TableCell className="font-mono whitespace-normal break-all">{row.running ?? t("unknown")}</TableCell>
                <TableCell className="font-mono whitespace-normal">{row.tested ?? t("notCompared")}</TableCell>
                <TableCell className="whitespace-normal">
                  <Badge variant={STATE_VARIANT[row.state]}>{t(`states.${row.state}`)}</Badge>
                  {row.reason && <span className="block text-sm text-muted-foreground">{t(`reasons.${row.reason}`, { status: row.status_code ?? "" })}</span>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>

      <section className="flex flex-col gap-3" aria-labelledby="installation-models-title" data-testid="installation-models">
        <h2 id="installation-models-title" className="text-lg font-semibold">
          {t("modelsTitle")}
        </h2>
        {models.stand_ins && (
          <p className="text-sm text-muted-foreground" data-testid="stand-ins">
            {t("standIns")}
          </p>
        )}
        <dl className="flex flex-col gap-3">
          {modelRows.map(({ key, model }) => (
            <div key={key} data-testid={`model-${key}`}>
              <dt className="text-sm text-muted-foreground">{t(`modelNames.${key}`)}</dt>
              <dd>
                {model ? <span className="font-mono break-all">{model.name}</span> : t("noNer")}
                {model?.revision && (
                  <span className="block font-mono text-sm break-all text-muted-foreground">
                    {t("revision", { revision: model.revision })}
                  </span>
                )}
              </dd>
            </div>
          ))}
        </dl>
        <p className="text-sm text-muted-foreground">
          {t("chatModels")}{" "}
          <Link href="/models" className="text-foreground underline underline-offset-4">
            {t("openModels")}
          </Link>
        </p>
      </section>

      <ConversionSection conversion={conversion} />
    </>
  );
}

// FOLLOWUP-337: the converter values from the environment (CONVERT_*). The sum of documents x
// threads is set against the cores the backend sees; the cores are information. FOLLOWUP-339: the
// thread count may be set here by a superadmin with write access (a console value wins over
// CONVERT_THREADS); everything else stays read only.
function ConversionSection({ conversion }: { conversion: ConversionSettings }) {
  const t = useTranslations("Installation.conversion");
  const { me } = useSession();
  const canChange = me.user.is_superadmin && me.access === "edit";
  const rows = [
    {
      key: "cpu-limit",
      label: t("cpuLimit"),
      value: t("cpuLimitValue", { seconds: conversion.cpu_limit_seconds, source: t(`sources.${conversion.cpu_limit_source}`) }),
    },
    { key: "layout", label: t("layout"), value: t("seconds", { seconds: conversion.layout_timeout_seconds }) },
    { key: "timeout", label: t("timeout"), value: t("seconds", { seconds: conversion.timeout_seconds }) },
  ];
  return (
    <section className="flex flex-col gap-3" aria-labelledby="installation-conversion-title" data-testid="installation-conversion">
      <h2 id="installation-conversion-title" className="text-lg font-semibold">
        {t("title")}
      </h2>
      <p className="text-sm text-muted-foreground">{t("body")}</p>
      <dl className="flex flex-col gap-3">
        <div data-testid="conversion-threads">
          <dt className="text-sm text-muted-foreground">{t("threads")}</dt>
          <dd className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{conversion.threads}</span>
            <Badge variant={conversion.threads_source === "console" ? "secondary" : "outline"} data-testid="conversion-threads-source" data-source={conversion.threads_source}>
              {t(`threadsSources.${conversion.threads_source}`)}
            </Badge>
            <span className="text-sm text-muted-foreground">{t("threadsEnvironment", { value: conversion.threads_environment })}</span>
          </dd>
        </div>
        {rows.map((row) => (
          <div key={row.key} data-testid={`conversion-${row.key}`}>
            <dt className="text-sm text-muted-foreground">{row.label}</dt>
            <dd className="font-mono">{row.value}</dd>
          </div>
        ))}
        <div>
          <dt className="text-sm text-muted-foreground">{t("total")}</dt>
          <dd className="font-mono" data-testid="conversion-total" data-over={String(conversion.over_cores)}>
            {t("totalValue", {
              documents: conversion.parallel_documents,
              threads: conversion.threads,
              total: conversion.threads_total,
              cores: conversion.cores,
            })}
          </dd>
        </div>
      </dl>
      {conversion.threads_source === "invalid" && (
        <p className="text-sm font-medium text-destructive" role="alert" data-testid="conversion-invalid">
          {t("invalid", { stored: conversion.threads_stored ?? "", code: conversion.threads_error ?? "" })}
        </p>
      )}
      {conversion.over_cores && (
        <p className="text-sm font-medium text-destructive" role="alert" data-testid="conversion-over">
          {t("over", { total: conversion.threads_total, cores: conversion.cores })}
        </p>
      )}
      {canChange && <ThreadsEditor conversion={conversion} />}
      <p className="text-sm text-muted-foreground">{t("coresInfo")}</p>
      <p className="text-sm text-muted-foreground">{canChange ? t("applies") : t("change")}</p>
    </section>
  );
}

// The value is checked here as the API checks it (1..threads_max); a sum above the cores is a
// warning before saving, never a reason to refuse.
function ThreadsEditor({ conversion }: { conversion: ConversionSettings }) {
  const t = useTranslations("Installation.conversion");
  const tErrors = useTranslations("Errors");
  const save = useSaveConvertThreads();
  const reset = useResetConvertThreads();
  const [draft, setDraft] = useState(String(conversion.threads));
  const [saved, setSaved] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const value = Number(draft);
  const valid = /^\d+$/.test(draft) && value >= 1 && value <= conversion.threads_max;
  const planned = conversion.parallel_documents * value;
  const pending = save.isPending || reset.isPending;

  async function run(call: () => Promise<{ threads: number }>) {
    setSaved(false);
    setFailure(null);
    try {
      const answer = await call();
      setDraft(String(answer.threads));
      setSaved(true);
    } catch (error) {
      setFailure(error);
    }
  }

  const code = failure instanceof ApiError ? failure.code : "unexpected_response";
  return (
    <form
      className="flex flex-col gap-2"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (valid) void run(() => save.mutateAsync(value));
      }}
    >
      <Label htmlFor="conversion-threads-input">{t("edit")}</Label>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          id="conversion-threads-input"
          type="number"
          inputMode="numeric"
          min={1}
          max={conversion.threads_max}
          step={1}
          className="w-28"
          value={draft}
          aria-invalid={!valid}
          aria-describedby="conversion-range"
          onChange={(event) => {
            setDraft(event.target.value);
            setSaved(false);
          }}
        />
        <Button type="submit" disabled={!valid || pending}>
          {t("save")}
        </Button>
        {conversion.threads_source !== "environment" && (
          <Button type="button" variant="outline" disabled={pending} onClick={() => void run(() => reset.mutateAsync())}>
            {t("reset")}
          </Button>
        )}
      </div>
      <p id="conversion-range" className={valid ? "text-sm text-muted-foreground" : "text-sm font-medium text-destructive"} data-testid="conversion-range">
        {t("range", { max: conversion.threads_max })}
      </p>
      {valid && planned > conversion.cores && (
        <p className="text-sm font-medium text-destructive" role="status" data-testid="conversion-over-planned">
          {t("overPlanned", { total: planned, cores: conversion.cores })}
        </p>
      )}
      {saved && (
        <p className="text-sm text-muted-foreground" role="status" data-testid="conversion-saved">
          {t("saved")}
        </p>
      )}
      {failure !== null && (
        <p className="text-sm font-medium text-destructive" role="alert" data-testid="conversion-error">
          {t("error", { message: tErrors(errorMessageKey(code)), code })}
        </p>
      )}
    </form>
  );
}
