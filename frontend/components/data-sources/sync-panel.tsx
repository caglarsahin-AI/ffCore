"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { SourceAdminGate } from "@/components/data-sources/admin-gate";
import { CheckField, FieldShell, SELECT } from "@/components/form-parts";
import { useAccess } from "@/components/session-provider";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { hasRole } from "@/lib/access";
import { useSyncDataSource } from "@/lib/api/data-sources-queries";
import type { DataSource, SyncRun } from "@/lib/api/data-sources-queries";

// "Sync now" (16-3-2): a developer queues a delta or full run of the whole pipeline (raw → silver
// → gold). Deleting past the source's limit (D4 prune_refused) is a project admin's choice, only
// on a full run, after a confirmation that names the limit and what the last refused run held back.
export function SyncPanel({ projectId, source, lastRefused }: { projectId: string; source: DataSource; lastRefused?: SyncRun }) {
  const t = useTranslations("DataSources.sync");
  const report = useReportError();
  const sync = useSyncDataSource(projectId, source.id);
  const { role } = useAccess(projectId);
  const [mode, setMode] = useState<"delta" | "full">(source.sync_mode);
  const [force, setForce] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const running = Boolean(source.active_run);
  const held = lastRefused?.errors.find((e) => e.code === "prune_refused");

  function start(forcePrune: boolean) {
    sync.mutate(
      { layer: "raw", mode, force_prune: forcePrune },
      {
        onSuccess: () => {
          setConfirming(false);
          setForce(false);
          toast.success(t("queued"));
        },
        onError: report,
      },
    );
  }

  return (
    <section className="flex flex-wrap items-end gap-4 rounded-lg border bg-card p-4" data-testid="data-source-sync">
      <FieldShell id="ds-sync-mode-now" label={t("mode")} hint={t(`modeHints.${mode}`)}>
        {(a11y) => (
          <select
            {...a11y}
            className={SELECT}
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as "delta" | "full");
              setForce(false);
            }}
          >
            <option value="delta">{t("modes.delta")}</option>
            <option value="full">{t("modes.full")}</option>
          </select>
        )}
      </FieldShell>
      {mode === "full" && hasRole(role, "admin") && (
        <CheckField id="ds-force-prune" label={t("force")} checked={force} onChange={setForce} />
      )}
      {force ? (
        <SourceAdminGate projectId={projectId}>
          <Button variant="destructive" onClick={() => setConfirming(true)} disabled={running || sync.isPending} data-testid="data-source-sync-force" data-write="">
            {t("startForced")}
          </Button>
        </SourceAdminGate>
      ) : (
        <WriteGate projectId={projectId}>
          <Button onClick={() => start(false)} disabled={running || sync.isPending} data-testid="data-source-sync-now" data-write="">
            {running ? t("running") : t("start")}
          </Button>
        </WriteGate>
      )}
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent data-testid="force-prune-dialog">
          <AlertDialogTitle>{t("confirmTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("confirmBody", { ratio: source.effective_prune_max_ratio })}</AlertDialogDescription>
          {held?.detail ? (
            // K-16-0050 A: the last refused run's own entry is the one source of these numbers.
            <p className="font-mono text-sm" data-testid="force-prune-last">
              {held.detail}
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">{t("noRefusedRun")}</p>
          )}
          <AlertDialogFooter>
            <Button variant="outline" onClick={() => setConfirming(false)}>
              {t("cancel")}
            </Button>
            <Button variant="destructive" onClick={() => start(true)} disabled={sync.isPending} data-testid="force-prune-confirm" data-write="">
              {t("confirm")}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
