"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { ImportReportView } from "@/components/users/import-report";
import { useReportError } from "@/components/use-report-error";
import { Button } from "@/components/ui/button";
import { WriteGate } from "@/components/write-gate";
import { useImportUsers } from "@/lib/api/identity-queries";
import type { ImportReport } from "@/lib/api/identity-queries";

// 17-3: CSV import of local accounts. "Check file" is the dry run (nothing written); "Apply"
// sends the same file again and shows the temporary passwords of the new accounts once.
export function ImportPanel() {
  const t = useTranslations("Users.import");
  const inputId = useId();
  const report = useReportError();
  const send = useImportUsers();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportReport | null>(null);

  const run = (dryRun: boolean) => {
    if (!file) return;
    send.mutate({ file, dryRun }, { onSuccess: setResult, onError: report });
  };

  return (
    <section className="flex flex-col gap-4 rounded-xl border bg-card p-6" aria-labelledby={`${inputId}-title`} data-testid="users-import">
      <div className="flex flex-col gap-1">
        <h2 id={`${inputId}-title`} className="font-medium">
          {t("title")}
        </h2>
        <p className="text-sm text-muted-foreground">{t("description")}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <label htmlFor={inputId} className="text-sm">
          {t("file")}
        </label>
        <input
          id={inputId}
          type="file"
          accept=".csv,text/csv"
          className="text-sm"
          data-testid="users-import-file"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setResult(null);
          }}
        />
        <WriteGate>
          <Button variant="outline" disabled={!file || send.isPending} onClick={() => run(true)} data-testid="users-import-check">
            {t("check")}
          </Button>
        </WriteGate>
        {result?.dry_run && (
          <WriteGate>
            <Button
              disabled={send.isPending || result.summary.create + result.summary.update === 0}
              onClick={() => run(false)}
              data-testid="users-import-apply"
            >
              {t("apply")}
            </Button>
          </WriteGate>
        )}
      </div>
      {result && <ImportReportView report={result} />}
    </section>
  );
}
