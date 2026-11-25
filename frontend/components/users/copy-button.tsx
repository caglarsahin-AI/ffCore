"use client";

import { useTranslations } from "next-intl";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";

// 17-3 r2 (R-17-0019 MINOR-3): a temporary password is shown once; this copies it. A refused
// clipboard (no permission, no secure context) is reported, never silently ignored.
export function CopyButton({ value, testId }: { value: string; testId?: string }) {
  const t = useTranslations("Users");
  const report = useReportError();
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      toast.success(t("copied"));
    } catch (error) {
      report(error);
    }
  }
  return (
    <Button type="button" variant="outline" size="sm" onClick={copy} data-testid={testId}>
      {t("copy")}
    </Button>
  );
}
