"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { CheckField, FieldShell, SELECT } from "@/components/form-parts";
import { ReindexStatusView } from "@/components/reindex-status";
import { useAccess } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { useReindex } from "@/lib/api/knowledge-queries";
import type { ReindexRequest, ReindexStatus } from "@/lib/api/knowledge-queries";

const LAYERS = ["silver", "gold"] as const satisfies readonly ReindexRequest["layer"][];

// "Rebuild a layer" (D3): silver from raw or gold from silver, changed documents or all of them.
// Under the form: what the latest rebuild does or how it ended (10-5).
// In read mode the fields are disabled too, not only the button (review r1 MINOR-2).
export function ReindexForm({ projectId, kbId, last }: { projectId: string; kbId: string; last?: ReindexStatus | null }) {
  const t = useTranslations("Documents");
  const tLayers = useTranslations("Documents.layers");
  const reindex = useReindex(projectId, kbId);
  const { canWrite } = useAccess(projectId);
  const report = useReportError();
  const [layer, setLayer] = useState<ReindexRequest["layer"]>("gold");
  const [full, setFull] = useState(false);

  function onRebuild() {
    reindex.mutate(
      { layer, full },
      {
        onSuccess: (accepted) => toast.success(t("reindexStarted", { count: accepted.documents })),
        onError: report,
      },
    );
  }

  return (
    <section className="flex flex-col gap-3 rounded-xl border bg-card p-6" data-testid="reindex-form">
      <h2 className="text-lg font-medium">{t("reindexTitle")}</h2>
      <p className="text-sm text-muted-foreground">{t("reindexHint")}</p>
      <fieldset disabled={!canWrite} className="flex min-w-0 flex-wrap items-end gap-4">
        <FieldShell id="reindex-layer" label={t("reindexLayer")}>
          {(a11y) => (
            <select {...a11y} className={SELECT} value={layer} onChange={(e) => setLayer(e.target.value as ReindexRequest["layer"])}>
              {LAYERS.map((value) => (
                <option key={value} value={value}>
                  {tLayers(value)}
                </option>
              ))}
            </select>
          )}
        </FieldShell>
        <CheckField id="reindex-full" label={t("reindexFull")} checked={full} onChange={setFull} />
        <WriteGate projectId={projectId}>
          <Button variant="outline" onClick={onRebuild} disabled={reindex.isPending} data-testid="reindex-button">
            {t("reindex")}
          </Button>
        </WriteGate>
      </fieldset>
      {last && <ReindexStatusView status={last} />}
    </section>
  );
}
