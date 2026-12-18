"use client";

import { ArrowLeftIcon } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { AclEditor } from "@/components/data-sources/acl-editor";
import { SourceAdminGate } from "@/components/data-sources/admin-gate";
import { EmptySource } from "@/components/data-sources/empty-source";
import { ItemTable } from "@/components/data-sources/item-table";
import { RunTable } from "@/components/data-sources/run-table";
import { SourceForm } from "@/components/data-sources/source-form";
import { SourceProgress } from "@/components/data-sources/source-progress";
import { scheduleValues, sourceState, sourceVariant } from "@/components/data-sources/source-status";
import { SourceTestResult } from "@/components/data-sources/source-test";
import { SyncPanel } from "@/components/data-sources/sync-panel";
import { QueryError, Screen } from "@/components/screen";
import { useSession } from "@/components/session-provider";
import { StatusPage } from "@/components/status-page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useReportError } from "@/components/use-report-error";
import { WriteGate } from "@/components/write-gate";
import {
  useDataSource,
  useDeleteDataSource,
  useRefreshAfterRun,
  useSyncRuns,
  useTestDataSource,
  useUpdateDataSource,
} from "@/lib/api/data-sources-queries";
import type { DataSource } from "@/lib/api/data-sources-queries";
import { isUnauthenticated } from "@/lib/login-redirect";

export default function DataSourcePage() {
  const { projectId } = useSession();
  const { sourceId } = useParams<{ sourceId: string }>();
  if (!projectId) return <StatusPage kind="selectProject" />;
  return <SourceDetail key={`${projectId}:${sourceId}`} projectId={projectId} sourceId={sourceId} />;
}

function SourceDetail({ projectId, sourceId }: { projectId: string; sourceId: string }) {
  const t = useTranslations("DataSources");
  const tState = useTranslations("State");
  const query = useDataSource(projectId, sourceId);
  if (query.isPending || (query.isError && isUnauthenticated(query.error))) {
    return <p className="text-muted-foreground">{tState("loading")}</p>;
  }
  if (query.isError) {
    return (
      <div className="flex flex-col gap-4">
        <BackLink label={t("back")} />
        <QueryError error={query.error} />
      </div>
    );
  }
  return <Loaded projectId={projectId} source={query.data} />;
}

function Loaded({ projectId, source }: { projectId: string; source: DataSource }) {
  const t = useTranslations("DataSources");
  const tState = useTranslations("State");
  const router = useRouter();
  const format = useFormatter();
  const report = useReportError();
  const remove = useDeleteDataSource(projectId);
  const update = useUpdateDataSource(projectId);
  const test = useTestDataSource(projectId);
  const running = Boolean(source.active_run);
  const runs = useSyncRuns(projectId, source.id, running);
  useRefreshAfterRun(projectId, source);
  const [editing, setEditing] = useState(false);
  const lastRefused = runs.data?.find((run) => run.prune_decision === "prune_refused");

  function onDelete() {
    if (!window.confirm(t("deleteConfirm", { name: source.name }))) return;
    remove.mutate(source.id, {
      onSuccess: () => {
        toast.success(tState("saved"));
        router.push("/data-sources");
      },
      onError: report,
    });
  }

  function onPause() {
    const status = source.status === "active" ? "paused" : "active";
    update.mutate(
      { id: source.id, body: { status, clear_prune_max_ratio: false, clear_text_filter: false } },
      { onSuccess: () => toast.success(tState("saved")), onError: report },
    );
  }

  const actions = (
    <div className="flex flex-wrap gap-2">
      <WriteGate projectId={projectId}>
        <Button variant="outline" onClick={() => test.mutate(source.id, { onError: report })} disabled={test.isPending} data-testid="data-source-test" data-write="">
          {t("test")}
        </Button>
      </WriteGate>
      <WriteGate projectId={projectId}>
        <Button variant="outline" onClick={onPause} disabled={update.isPending} data-testid="data-source-pause" data-write="">
          {source.status === "active" ? t("pause") : t("resume")}
        </Button>
      </WriteGate>
      <SourceAdminGate projectId={projectId}>
        <Button variant="outline" onClick={() => setEditing(true)} disabled={editing} data-testid="data-source-edit" data-write="">
          {t("edit")}
        </Button>
      </SourceAdminGate>
      <EmptySource projectId={projectId} source={source} />
      <SourceAdminGate projectId={projectId}>
        <Button variant="outline" onClick={onDelete} disabled={remove.isPending} data-testid="data-source-delete" data-write="">
          {t("delete")}
        </Button>
      </SourceAdminGate>
    </div>
  );

  const when = (iso: string | null) => (iso ? format.dateTime(new Date(iso), { dateStyle: "medium", timeStyle: "short" }) : t("never"));

  return (
    <div className="flex flex-col gap-4">
      <BackLink label={t("back")} />
      <Screen title={source.name} description={t("detailDescription")} action={actions}>
        <dl className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-4" data-testid="data-source-summary">
          <Fact label={t("key")} value={<span className="font-mono">{source.key}</span>} />
          <Fact
            label={t("kind")}
            value={`${t(`kinds.${source.kind}`)}${source.deployment ? ` · ${t(`deployments.${source.deployment}`)}` : ""}`}
          />
          <Fact
            label={t("state")}
            value={
              <Badge variant={sourceVariant(source)} data-testid="data-source-state">
                {t(`states.${sourceState(source)}`)}
              </Badge>
            }
          />
          <Fact label={t("scheduleLabel")} value={t(`schedule.${source.schedule.kind as "manual"}`, scheduleValues(source.schedule))} />
          <Fact label={t("syncMode")} value={t(`syncModes.${source.sync_mode}`)} />
          <Fact label={t("pruneLimit")} value={<span className="font-mono">{source.effective_prune_max_ratio}</span>} />
          <Fact
            label={t("parallelDocuments")}
            value={
              <span className="font-mono" data-testid="data-source-parallel-documents">
                {source.parallel_documents}
              </span>
            }
          />
          <Fact label={t("lastSync")} value={when(source.last_sync_at)} />
          <Fact label={t("items")} value={<span className="font-mono">{format.number(source.items)}</span>} />
          <Fact label={t("credentials")} value={source.secret ? t("credentialsStored") : t("none")} />
          <Fact label={t("lastError")} value={<span className="font-mono">{source.last_error ?? t("none")}</span>} />
        </dl>
        {test.data && <SourceTestResult result={test.data} />}
        {editing && <SourceForm projectId={projectId} source={source} onDone={() => setEditing(false)} />}
        {source.schedule_stopped && (
          <p className="rounded-md border border-destructive p-3 text-sm text-destructive" role="alert" data-testid="schedule-stopped">
            {t(`scheduleStopped.${source.schedule_stopped}.detail`)}
          </p>
        )}
        <SyncPanel projectId={projectId} source={source} lastRefused={lastRefused} />
        <SourceProgress
          projectId={projectId}
          sourceId={source.id}
          run={runs.data?.find((run) => run.id === source.active_run?.id)}
          running={running}
        />
        <Tabs defaultValue="runs">
          <TabsList>
            <TabsTrigger value="runs">{t("tabs.runs")}</TabsTrigger>
            <TabsTrigger value="items">{t("tabs.items")}</TabsTrigger>
            <TabsTrigger value="acl">{t("tabs.acl")}</TabsTrigger>
          </TabsList>
          <TabsContent value="runs" className="pt-2">
            <RunTable projectId={projectId} sourceId={source.id} running={running} />
          </TabsContent>
          <TabsContent value="items" className="pt-2">
            <ItemTable projectId={projectId} sourceId={source.id} kbId={source.kb_id} />
          </TabsContent>
          <TabsContent value="acl" className="pt-2">
            <AclEditor projectId={projectId} source={source} />
          </TabsContent>
        </Tabs>
      </Screen>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function BackLink({ label }: { label: string }) {
  return (
    <Link href="/data-sources" className="inline-flex items-center gap-1 text-sm text-primary underline-offset-4 hover:underline">
      <ArrowLeftIcon className="size-4" />
      {label}
    </Link>
  );
}
