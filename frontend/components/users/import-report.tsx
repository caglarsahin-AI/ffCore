"use client";

import { useTranslations } from "next-intl";

import { CopyButton } from "@/components/users/copy-button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ImportReport } from "@/lib/api/identity-queries";

type RowCodeKey = "rowCodes.invalid_email";

// POST /users/import's answer (17-1): every row with its file line number. A refused row says
// why (the code too, for support); the applied answer carries each new account's temporary
// password, shown here once and never again (the backend keeps no clear copy).
export function ImportReportView({ report }: { report: ImportReport }) {
  const t = useTranslations("Users.import");
  const passwords = !report.dry_run && report.rows.some((row) => row.temporary_password);
  return (
    <div className="flex flex-col gap-3" data-testid="import-report">
      <p className="text-sm" data-testid="import-summary">
        {t("summary", report.summary)}
      </p>
      {passwords && (
        <p role="alert" className="rounded-md border border-destructive/40 p-3 text-sm" data-testid="import-passwords-once">
          {t("passwordsOnce")}
        </p>
      )}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("line")}</TableHead>
            <TableHead>{t("email")}</TableHead>
            <TableHead>{t("result")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {report.rows.map((row) => (
            <TableRow key={row.line} data-testid={`import-row-${row.line}`}>
              <TableCell>{row.line}</TableCell>
              <TableCell className="break-all">{row.email ?? ""}</TableCell>
              <TableCell>
                <div className="flex flex-col gap-1">
                  <span className={row.action === "error" ? "text-destructive" : undefined}>
                    {t(`actions.${row.action}`)}
                  </span>
                  {row.code && (
                    <span className="text-xs text-muted-foreground">
                      {t.has(`rowCodes.${row.code}` as RowCodeKey) ? t(`rowCodes.${row.code}` as RowCodeKey) : ""}{" "}
                      <code>{row.code}</code>
                    </span>
                  )}
                  {row.temporary_password && (
                    <span className="flex flex-wrap items-center gap-x-2 text-xs">
                      <span>{t("passwordLabel")}</span>
                      <code className="select-all" data-testid={`import-password-${row.line}`}>
                        {row.temporary_password}
                      </code>
                      <CopyButton value={row.temporary_password} testId={`import-copy-${row.line}`} />
                    </span>
                  )}
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
