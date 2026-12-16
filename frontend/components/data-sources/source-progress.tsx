"use client";

import { useFormatter, useTranslations } from "next-intl";

import { useSourceDocumentStatus } from "@/lib/api/data-sources-queries";
import type { SyncRun } from "@/lib/api/data-sources-queries";
import { DOCUMENT_STATES, runPercent } from "@/components/data-sources/source-status";

// 10-6: how far the active run is, and in which state the source's documents are. A document that
// failed stays in sight here also when its run ended as completed.
export function SourceProgress({ projectId, sourceId, run, running }: { projectId: string; sourceId: string; run?: SyncRun; running: boolean }) {
  const t = useTranslations("DataSources.progress");
  const tRuns = useTranslations("DataSources.runs");
  const format = useFormatter();
  const status = useSourceDocumentStatus(projectId, sourceId, running);
  const percent = run && runPercent(run);
  const counts = status.data;

  return (
    <section className="flex flex-col gap-4 rounded-lg border bg-card p-4" data-testid="source-progress">
      {run && (
        <div className="flex flex-col gap-2" data-testid="active-run" data-layer={run.layer}>
          <h2 className="text-sm font-medium">
            {t("run", { layer: tRuns(`layers.${run.layer}`), mode: tRuns(`modes.${run.mode}`), status: tRuns(`statuses.${run.status as "running"}`) })}
          </h2>
          {run.status === "running" && !run.empty && (
            <>
              <p className="text-sm" data-testid="active-run-done">
                {run.total == null
                  ? t("processed", { listed: run.listed })
                  : percent === null
                    ? t("processedOf", { listed: run.listed, total: run.total ?? 0 })
                    : t("processedPercent", { listed: run.listed, total: run.total ?? 0, percent: percent ?? 0 })}
              </p>
              {percent !== null && <progress className="h-2 w-full accent-primary" value={percent} max={100} aria-label={t("label")} />}
              {run.errors.length > 0 && (
                <p className="text-sm font-medium text-destructive" data-testid="active-run-errors">
                  {t("errors", { count: run.errors.length })}
                </p>
              )}
            </>
          )}
        </div>
      )}
      <div className="flex flex-col gap-2">
        <h2 className="text-sm font-medium">{t("documents")}</h2>
        {status.isError && <p className="text-sm text-destructive">{t("unavailable")}</p>}
        {counts && (
          <dl className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-6" data-testid="source-documents">
            {DOCUMENT_STATES.map(({ name, trouble }) => (
              <div key={name} className="flex flex-col gap-0.5">
                <dt className="text-muted-foreground">{t(`states.${name}`)}</dt>
                <dd className={`font-mono ${trouble && counts[name] > 0 ? "font-medium text-destructive" : ""}`} data-testid={`source-documents-${name}`}>
                  {format.number(counts[name])}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </section>
  );
}
