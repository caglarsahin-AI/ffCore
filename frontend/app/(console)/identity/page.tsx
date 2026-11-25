"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { MappingTable } from "@/components/identity/mapping-table";
import { EmptyState, QueryError, Screen } from "@/components/screen";
import { useReportError } from "@/components/use-report-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { WriteGate } from "@/components/write-gate";
import { useAllMappings, useIdentityProviders, useTestIdentityProvider } from "@/lib/api/identity-queries";
import type { IdentityProviders, ProviderState, ProviderTest } from "@/lib/api/identity-queries";

// 17-3 (K-17-0020 S1): how people sign in, superadmin only. Provider settings are the
// installation's configuration (.env, secrets): the screen shows state and runs the connection
// test, never a setting value. Below, every project's group mappings, read only.
export default function IdentityPage() {
  const t = useTranslations("Identity");
  const tState = useTranslations("State");
  const tMappings = useTranslations("Mappings");
  const providers = useIdentityProviders();
  const mappings = useAllMappings();

  return (
    <Screen title={t("title")} description={t("description")}>
      {providers.isPending ? (
        <p className="text-muted-foreground">{tState("loading")}</p>
      ) : providers.isError ? (
        <QueryError error={providers.error} />
      ) : (
        <Providers data={providers.data} />
      )}
      <section className="flex flex-col gap-3" aria-labelledby="identity-mappings-title" data-testid="identity-all-mappings">
        <div className="flex flex-col gap-1">
          <h2 id="identity-mappings-title" className="font-medium">
            {t("mappingsTitle")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("mappingsDescription")}</p>
        </div>
        {mappings.isPending ? (
          <p className="text-muted-foreground">{tState("loading")}</p>
        ) : mappings.isError ? (
          <QueryError error={mappings.error} />
        ) : mappings.data.data.length === 0 ? (
          <EmptyState title={tMappings("emptyTitle")} body={t("mappingsDescription")} />
        ) : (
          <MappingTable rows={mappings.data.data} showProject />
        )}
      </section>
    </Screen>
  );
}

function Providers({ data }: { data: IdentityProviders }) {
  const t = useTranslations("Identity");
  const format = useFormatter();
  const byName = (name: "ldap" | "oidc") => data.providers.find((p) => p.provider === name);
  const sync = data.last_sync;
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <section className="flex flex-col gap-2 rounded-xl border bg-card p-4" data-testid="provider-local">
        <CardTitle title={t("providers.local")} on={data.local_login !== "off"} />
        <Facts>
          <Fact label={t("localLogin")}>{t(`localLoginValues.${data.local_login}`)}</Fact>
        </Facts>
      </section>
      <ProviderCard name="ldap" state={byName("ldap")} />
      <ProviderCard name="oidc" state={byName("oidc")} />
      <div className="md:col-span-3" data-testid="identity-last-sync">
        <Facts>
          <Fact label={t("lastSync")}>
            {sync ? (
              <span className="flex flex-wrap gap-x-3">
                <span>{format.dateTime(new Date(sync.at), { dateStyle: "medium", timeStyle: "short" })}</span>
                <code>{sync.outcome}</code>
                {sync.checked !== null && sync.checked !== undefined && (
                  <span>{t("lastSyncDeactivated", { checked: sync.checked, deactivated: sync.deactivated ?? 0 })}</span>
                )}
              </span>
            ) : (
              t("lastSyncNever")
            )}
          </Fact>
        </Facts>
      </div>
    </div>
  );
}

// Label and value pairs without literal punctuation in the markup (UI text only from messages).
function Facts({ children }: { children: React.ReactNode }) {
  return <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">{children}</dl>;
}

function Fact({ label, children, alert = false }: { label: string; children: React.ReactNode; alert?: boolean }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={alert ? "break-all text-destructive" : "break-all"}>{children}</dd>
    </>
  );
}

function CardTitle({ title, on }: { title: string; on: boolean }) {
  const t = useTranslations("Identity");
  return (
    <div className="flex items-start justify-between gap-2">
      <h2 className="font-medium">{title}</h2>
      <Badge variant={on ? "default" : "outline"}>{on ? t("enabled") : t("disabled")}</Badge>
    </div>
  );
}

function ProviderCard({ name, state }: { name: "ldap" | "oidc"; state: ProviderState | undefined }) {
  const t = useTranslations("Identity");
  const test = useTestIdentityProvider();
  const report = useReportError();
  const [result, setResult] = useState<ProviderTest | null>(null);
  const on = Boolean(state?.enabled);
  return (
    <section className="flex flex-col gap-2 rounded-xl border bg-card p-4" data-testid={`provider-${name}`}>
      <CardTitle title={t(`providers.${name}`)} on={on} />
      {on && state && (
        <>
          <p className="text-sm">{t("accounts", { count: state.accounts })}</p>
          <Facts>
            {state.issuer_host && (
              <Fact label={t("issuer")}>
                <code>{state.issuer_host}</code>
              </Fact>
            )}
            {state.transport && <Fact label={t("transport")}>{state.transport}</Fact>}
            {state.code && (
              <Fact label={t("problem")} alert>
                <code role="alert">{state.code}</code>
              </Fact>
            )}
          </Facts>
          <div className="flex flex-wrap items-center gap-2">
            {/* The test changes nothing but is audited and needs superadmin edit (17-1). */}
            <WriteGate>
              <Button
                variant="outline"
                size="sm"
                disabled={test.isPending}
                onClick={() => test.mutate(name, { onSuccess: setResult, onError: report })}
                data-testid="provider-test"
              >
                {test.isPending ? t("testing") : t("test")}
              </Button>
            </WriteGate>
            {result && (
              <span
                className={result.ok ? "flex flex-wrap gap-x-2 text-sm" : "flex flex-wrap gap-x-2 text-sm text-destructive"}
                role="status"
                data-testid="provider-test-result"
              >
                <span>{result.ok ? t("testOk") : t("testFailed")}</span>
                <span>{t("testElapsed", { ms: result.elapsed_ms })}</span>
                {result.code && <code>{result.code}</code>}
              </span>
            )}
          </div>
        </>
      )}
    </section>
  );
}
