"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import { QueryError } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PRODUCTS, VectorStoreStatus } from "@/components/vector-store-in-use";
import { useInstallation } from "@/lib/api/installation-queries";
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

  const { vector_store: store, components, models } = query.data;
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
    </>
  );
}
