"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { SourceAdminGate } from "@/components/data-sources/admin-gate";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { useEmptyDataSource } from "@/lib/api/data-sources-queries";
import type { DataSource } from "@/lib/api/data-sources-queries";

// FOLLOWUP-273: "Empty source" (a project admin's), the step before deleting a source. The run never
// asks the source, so it also works when the source system is gone. The confirmation names how
// many items go; an active source with a schedule is refused here as the API would
// (data_source_scheduled): it would read everything again.
export function EmptySource({ projectId, source }: { projectId: string; source: DataSource }) {
  const t = useTranslations("DataSources.empty");
  const report = useReportError();
  const empty = useEmptyDataSource(projectId, source.id);
  const [confirming, setConfirming] = useState(false);
  const running = Boolean(source.active_run);
  const scheduled = source.status === "active" && source.schedule.kind !== "manual";

  function start() {
    empty.mutate(undefined, {
      onSuccess: () => {
        setConfirming(false);
        toast.success(t("queued"));
      },
      onError: report,
    });
  }

  return (
    <>
      <SourceAdminGate projectId={projectId}>
        <Button variant="outline" onClick={() => setConfirming(true)} disabled={running || empty.isPending} data-testid="data-source-empty" data-write="">
          {t("action")}
        </Button>
      </SourceAdminGate>
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent data-testid="empty-source-dialog">
          <AlertDialogTitle>{t("title", { name: source.name })}</AlertDialogTitle>
          <AlertDialogDescription>{t("body", { count: source.items })}</AlertDialogDescription>
          {scheduled && (
            <p className="text-sm text-destructive" data-testid="empty-source-scheduled">
              {t("scheduled")}
            </p>
          )}
          <AlertDialogFooter>
            <Button variant="outline" onClick={() => setConfirming(false)}>
              {t("cancel")}
            </Button>
            <Button variant="destructive" onClick={start} disabled={scheduled || running || empty.isPending} data-testid="empty-source-confirm" data-write="">
              {t("confirm")}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
