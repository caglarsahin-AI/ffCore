"use client";

import { useNow, useTranslations } from "next-intl";
import { useId, useState } from "react";
import { toast } from "sonner";

import { CheckField, FieldShell, SELECT } from "@/components/form-parts";
import { ReindexStatusView } from "@/components/reindex-status";
import { useAccess } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import { useCancelReindex, useReindex } from "@/lib/api/knowledge-queries";
import type { ReindexRequest, ReindexStatus } from "@/lib/api/knowledge-queries";
import { reindexActive, reindexLocked } from "@/lib/knowledge";

const LAYERS = ["silver", "gold"] as const satisfies readonly ReindexRequest["layer"][];

// "Rebuild a layer" (D3): silver from raw or gold from silver, changed documents or all of them.
// Under the form: what the latest rebuild does or how it ended (10-5).
// In read mode the fields are disabled too, not only the button (review r1 MINOR-2).
// FOLLOWUP-323: one rebuild at a time per knowledge base. While one is open and shows a sign of
// life the button is closed and says why; an open rebuild can be cancelled (also a stale one,
// whose worker may be gone).
export function ReindexForm({ projectId, kbId, last }: { projectId: string; kbId: string; last?: ReindexStatus | null }) {
  const t = useTranslations("Documents");
  const tLayers = useTranslations("Documents.layers");
  const tRebuild = useTranslations("Documents.rebuild");
  const reindex = useReindex(projectId, kbId);
  const cancel = useCancelReindex(projectId, kbId);
  const now = useNow({ updateInterval: 30_000 });
  const locked = reindexLocked(last, now);
  const lockedId = useId();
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
          <Button
            variant="outline"
            onClick={onRebuild}
            disabled={reindex.isPending || locked}
            aria-describedby={locked ? lockedId : undefined}
            data-testid="reindex-button"
          >
            {t("reindex")}
          </Button>
        </WriteGate>
        {last && reindexActive(last) && (
          <WriteGate projectId={projectId}>
            <Button
              variant="outline"
              onClick={() => cancel.mutate(undefined, { onError: report })}
              disabled={cancel.isPending || last.cancel_requested}
              data-testid="reindex-cancel"
            >
              {tRebuild("cancel")}
            </Button>
          </WriteGate>
        )}
      </fieldset>
      {locked && (
        <p id={lockedId} className="text-sm text-muted-foreground" data-testid="reindex-locked">
          {tRebuild("locked")}
        </p>
      )}
      {last && <ReindexStatusView status={last} />}
    </section>
  );
}
