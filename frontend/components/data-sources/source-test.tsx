"use client";

import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { errorMessageKey } from "@/lib/api/errors";
import type { SourceConnectionTest } from "@/lib/api/data-sources-queries";

// The answer of POST .../test on a registered source: reachable or not, how many items the source
// would list (its count), and a coded refusal or warning (e.g. SharePoint `item_path_missing`
// with the number of files whose folder could not be told; 16-3-1 r2).
export function SourceTestResult({ result }: { result: SourceConnectionTest }) {
  const t = useTranslations("DataSources.testResult");
  const tErrors = useTranslations("Errors");
  return (
    <section className="flex flex-wrap items-center gap-3 rounded-lg border bg-card p-4 text-sm" role="status" data-testid="data-source-test-result">
      <Badge variant={result.reachable ? "default" : "destructive"}>{result.reachable ? t("reachable") : t("unreachable")}</Badge>
      {result.count != null && <span>{t("count", { count: result.count })}</span>}
      {result.error_code && (
        <span>
          {tErrors(errorMessageKey(result.error_code))} <span className="font-mono text-muted-foreground">{result.error_code}</span>
        </span>
      )}
      {result.detail && <span className="font-mono text-muted-foreground">{result.detail}</span>}
    </section>
  );
}
