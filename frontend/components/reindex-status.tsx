"use client";

import { useFormatter, useNow, useTranslations } from "next-intl";

import type { ReindexStatus } from "@/lib/api/knowledge-queries";
import { reindexActive, reindexScope, reindexStale } from "@/lib/knowledge";

// The latest rebuild of the knowledge base (10-5): what it takes, how far it is and how it ended.
// Only the state sentence is announced, not every counter.
export function ReindexStatusView({ status }: { status: ReindexStatus }) {
  const t = useTranslations("Documents.rebuild");
  const tDocuments = useTranslations("Documents");
  const format = useFormatter();
  const now = useNow({ updateInterval: 30_000 });
  const time = (value: string | null) => value && format.dateTime(new Date(value), { dateStyle: "short", timeStyle: "medium" });
  // Null for everyone but the project admin: then "Completed" could hide documents that failed.
  const { documents, done, failed } = status;
  const ended = failed === null ? "finished" : failed > 0 ? "completedWithFailures" : "completed";
  const state = status.status === "completed" ? ended : status.status;
  const trouble = status.status === "failed" || (failed ?? 0) > 0;
  const facts: { label: string; value: React.ReactNode; testId?: string }[] = [
    { label: tDocuments("reindexLayer"), value: <span className="font-mono">{tDocuments(`layers.${status.layer}`)}</span> },
    { label: t("scope"), value: t(`scopes.${reindexScope(status)}`, { preset: status.preset ?? "" }), testId: "reindex-scope" },
    { label: t("done"), value: done !== null && documents !== null && t("doneOf", { done, documents }), testId: "reindex-done" },
    { label: t("failed"), value: failed !== null && format.number(failed), testId: "reindex-failed" },
    { label: t("requested"), value: time(status.requested_at) },
    { label: t("started"), value: time(status.started_at) },
    { label: t("finished"), value: time(status.finished_at) },
    { label: t("error"), value: status.error && <span className="font-mono break-all">{status.error}</span> },
  ];
  return (
    <div className="flex flex-col gap-2 border-t pt-4" data-testid="reindex-status" data-status={status.status}>
      <h3 className="text-sm font-medium">{t("title")}</h3>
      <p role="status" className={trouble ? "font-medium text-destructive" : "font-medium"}>
        {t(`states.${state}`, { count: failed ?? 0 })}
      </p>
      {reindexActive(status) && status.cancel_requested && (
        <p className="text-sm" data-testid="reindex-cancel-requested">
          {t("cancelRequested")}
        </p>
      )}
      {/* Information only: the API says whether the lock holds. Hours in the queue are usual. */}
      {reindexActive(status) && status.locked && reindexStale(status, now) && (
        <p className="text-sm" data-testid="reindex-stale">
          {t("stale")}
        </p>
      )}
      {reindexActive(status) && !status.locked && (
        <p className="text-sm" data-testid="reindex-abandoned">
          {t("abandoned")}
        </p>
      )}
      {failed === null && <p className="text-sm text-muted-foreground">{t("countsHidden")}</p>}
      <dl className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {facts.map(
          ({ label, value, testId }) =>
            value && (
              <div key={label} className="flex flex-col gap-0.5">
                <dt className="text-muted-foreground">{label}</dt>
                <dd data-testid={testId}>{value}</dd>
              </div>
            ),
        )}
      </dl>
    </div>
  );
}
