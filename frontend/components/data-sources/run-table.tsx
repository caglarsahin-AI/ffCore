"use client";

import { useFormatter, useTranslations } from "next-intl";
import { Fragment, useState } from "react";

import { isWarningDecision, runVariant } from "@/components/data-sources/source-status";
import { ListState } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollTable } from "@/components/data-sources/scroll-table";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { errorMessageKey } from "@/lib/api/errors";
import { PRUNE_DECISIONS, useCancelRun, useSyncRuns } from "@/lib/api/data-sources-queries";
import type { SyncRun } from "@/lib/api/data-sources-queries";

const ACTIVE = new Set(["queued", "running"]);

// The source's runs, newest first: what each layer added, changed, deleted or skipped, the prune
// decision (D4) with the counts before and after, and every error. A queued or running run can be
// cancelled (it stops between items, brief 16 "iptal edilebilir").
export function RunTable({ projectId, sourceId, running }: { projectId: string; sourceId: string; running: boolean }) {
  const t = useTranslations("DataSources.runs");
  const tTabs = useTranslations("DataSources.tabs");
  const tErrors = useTranslations("Errors");
  const format = useFormatter();
  const report = useReportError();
  const runs = useSyncRuns(projectId, sourceId, running);
  const cancel = useCancelRun(projectId, sourceId);
  const [open, setOpen] = useState<string | null>(null);
  const when = (iso: string | null) => (iso ? format.dateTime(new Date(iso), { dateStyle: "short", timeStyle: "medium" }) : "");
  const decision = (run: SyncRun) =>
    run.prune_decision && (PRUNE_DECISIONS as readonly string[]).includes(run.prune_decision)
      ? t(`decisions.${run.prune_decision as (typeof PRUNE_DECISIONS)[number]}`)
      : (run.prune_decision ?? "");

  return (
    <ListState query={runs} empty={{ title: t("emptyTitle"), body: t("emptyBody") }}>
      {(rows) => (
        <ScrollTable label={tTabs("runs")} data-testid="data-source-runs">
          <TableHeader>
            <TableRow>
              <TableHead>{t("started")}</TableHead>
              <TableHead>{t("layer")}</TableHead>
              <TableHead>{t("status")}</TableHead>
              <TableHead className="text-right">{t("processed")}</TableHead>
              <TableHead className="text-right">{t("added")}</TableHead>
              <TableHead className="text-right">{t("updated")}</TableHead>
              <TableHead className="text-right">{t("unchanged")}</TableHead>
              <TableHead className="text-right">{t("deleted")}</TableHead>
              <TableHead className="text-right">{t("skipped")}</TableHead>
              <TableHead>{t("prune")}</TableHead>
              <TableHead className="text-right">{t("errors")}</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((run) => (
              <Fragment key={run.id}>
                <TableRow data-testid={`data-source-run-${run.layer}`} data-status={run.status}>
                  <TableCell className="text-sm">{when(run.started_at ?? run.created_at)}</TableCell>
                  <TableCell>
                    {t(`layers.${run.layer}`)}
                    <span className="text-muted-foreground">{` · ${t(`modes.${run.mode}`)}`}</span>
                    {run.force_prune && <Badge variant="destructive" className="ml-2">{t("forced")}</Badge>}
                    {run.empty && (
                      <Badge variant="destructive" className="ml-2" data-testid={`run-empty-${run.id}`}>
                        {t("emptied")}
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell>
                    <Badge variant={runVariant(run.status)}>{t(`statuses.${run.status as "queued"}`)}</Badge>
                    {run.error && <div className="font-mono text-xs text-destructive">{run.error}</div>}
                  </TableCell>
                  <TableCell className="text-right font-mono whitespace-nowrap" data-testid={`run-processed-${run.id}`}>
                    {run.total == null ? run.listed : `${run.listed} / ${run.total}`}
                  </TableCell>
                  <TableCell className="text-right font-mono">{run.added}</TableCell>
                  <TableCell className="text-right font-mono">{run.updated}</TableCell>
                  <TableCell className="text-right font-mono">{run.unchanged}</TableCell>
                  <TableCell className="text-right font-mono">{run.deleted}</TableCell>
                  <TableCell className="text-right font-mono">{run.skipped}</TableCell>
                  <TableCell>
                    {run.prune_decision && (
                      <span className={isWarningDecision(run.prune_decision) ? "text-destructive" : undefined} data-testid="run-prune-decision">
                        {decision(run)}
                        {run.count_before !== null && (
                          <span className="block font-mono text-xs text-muted-foreground">
                            {t("counts", { before: run.count_before, after: run.count_after ?? "-" })}
                          </span>
                        )}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    {run.errors.length > 0 ? (
                      <Button variant="link" size="sm" onClick={() => setOpen(open === run.id ? null : run.id)} aria-expanded={open === run.id}>
                        {run.errors.length}
                      </Button>
                    ) : (
                      <span className="font-mono">{0}</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {ACTIVE.has(run.status) && !run.cancel_requested && (
                      <WriteGate projectId={projectId}>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => cancel.mutate(run.id, { onError: report })}
                          disabled={cancel.isPending}
                          data-testid="data-source-run-cancel"
                          data-write=""
                        >
                          {t("cancel")}
                        </Button>
                      </WriteGate>
                    )}
                    {run.cancel_requested && ACTIVE.has(run.status) && <span className="text-sm text-muted-foreground">{t("cancelling")}</span>}
                  </TableCell>
                </TableRow>
                {open === run.id && (
                  <TableRow>
                    <TableCell colSpan={12}>
                      <ul className="flex flex-col gap-1 text-sm" data-testid="data-source-run-errors">
                        {run.errors.map((error, k) => (
                          <li key={k}>
                            <span>{tErrors(errorMessageKey(error.code))}</span>{" "}
                            <span className="font-mono text-muted-foreground">
                              {[error.code, error.external_id, error.detail].filter(Boolean).join(" · ")}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            ))}
          </TableBody>
        </ScrollTable>
      )}
    </ListState>
  );
}
