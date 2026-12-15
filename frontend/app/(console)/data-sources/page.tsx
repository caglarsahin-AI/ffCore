"use client";

import { PlusIcon } from "lucide-react";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { SourceAdminGate } from "@/components/data-sources/admin-gate";
import { SourceForm } from "@/components/data-sources/source-form";
import { scheduleValues, sourceState, sourceVariant } from "@/components/data-sources/source-status";
import { ListState, Screen } from "@/components/screen";
import { useSession } from "@/components/session-provider";
import { StatusPage } from "@/components/status-page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollTable } from "@/components/data-sources/scroll-table";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useDataSources } from "@/lib/api/data-sources-queries";

// Data sources (16): a network folder, Confluence, Jira or SharePoint synced into a knowledge base
// (raw → silver → gold). Developers read them; registering and syncing is a project admin's.
export default function DataSourcesPage() {
  const { projectId } = useSession();
  if (!projectId) return <StatusPage kind="selectProject" />;
  return <SourceList key={projectId} projectId={projectId} />;
}

function SourceList({ projectId }: { projectId: string }) {
  const t = useTranslations("DataSources");
  const format = useFormatter();
  const sources = useDataSources(projectId);
  const [adding, setAdding] = useState(false);

  const action = (
    <SourceAdminGate projectId={projectId}>
      <Button onClick={() => setAdding(true)} disabled={adding} data-testid="primary-action" data-write="">
        <PlusIcon />
        {t("add")}
      </Button>
    </SourceAdminGate>
  );

  return (
    <Screen title={t("title")} description={t("description")} action={action}>
      {adding && <SourceForm projectId={projectId} onDone={() => setAdding(false)} />}
      <ListState query={sources} empty={{ title: t("emptyTitle"), body: t("emptyBody") }}>
        {(rows) => (
          <ScrollTable label={t("title")} data-testid="data-source-table">
            <TableHeader>
              <TableRow>
                <TableHead>{t("name")}</TableHead>
                <TableHead>{t("kind")}</TableHead>
                <TableHead>{t("state")}</TableHead>
                <TableHead>{t("scheduleLabel")}</TableHead>
                <TableHead>{t("lastSync")}</TableHead>
                <TableHead className="text-right">{t("items")}</TableHead>
                <TableHead>{t("lastError")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((source) => (
                <TableRow key={source.id} data-testid={`data-source-${source.key}`}>
                  <TableCell>
                    <Link className="font-medium text-primary underline-offset-4 hover:underline" href={`/data-sources/${source.id}`}>
                      {source.name}
                    </Link>
                    <div className="font-mono text-xs text-muted-foreground">{source.key}</div>
                  </TableCell>
                  <TableCell>
                    {t(`kinds.${source.kind}`)}
                    {source.deployment && <span className="text-muted-foreground">{` · ${t(`deployments.${source.deployment}`)}`}</span>}
                  </TableCell>
                  <TableCell>
                    <Badge variant={sourceVariant(source)} data-testid="data-source-state">
                      {t(`states.${sourceState(source)}`)}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {t(`schedule.${source.schedule.kind as "manual"}`, scheduleValues(source.schedule))}
                    {source.schedule_stopped && (
                      <p className="max-w-64 text-xs whitespace-normal text-destructive" data-testid="schedule-stopped">
                        {t(`scheduleStopped.${source.schedule_stopped}.row`)}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>
                    {source.last_sync_at ? format.dateTime(new Date(source.last_sync_at), { dateStyle: "short", timeStyle: "short" }) : t("never")}
                  </TableCell>
                  <TableCell className="text-right font-mono">{format.number(source.items)}</TableCell>
                  <TableCell className="font-mono text-sm">{source.last_error ?? t("none")}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </ScrollTable>
        )}
      </ListState>
    </Screen>
  );
}
