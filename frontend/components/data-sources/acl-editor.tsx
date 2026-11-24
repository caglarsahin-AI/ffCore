"use client";

import { TriangleAlertIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { SourceAdminGate, useCanChangeSources } from "@/components/data-sources/admin-gate";
import { SELECT } from "@/components/form-parts";
import { QueryError } from "@/components/screen";
import { useAccess } from "@/components/session-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollTable } from "@/components/data-sources/scroll-table";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useReportError } from "@/components/use-report-error";
import { ROLES, hasRole } from "@/lib/access";
import { useAclGroups, useAclMappings, usePutAclMappings } from "@/lib/api/data-sources-queries";
import type { AclMapping, AclMappingIn, DataSource } from "@/lib/api/data-sources-queries";
import { useMembers } from "@/lib/api/queries";

type Row = { external_group: string; target: "role" | "user"; value: string };
const WILDCARD = "*";

const toRow = (m: AclMapping): Row =>
  m.user_id ? { external_group: m.external_group, target: "user", value: m.user_id } : { external_group: m.external_group, target: "role", value: m.role ?? "analyst" };
const toBody = (r: Row): AclMappingIn =>
  r.target === "user" ? { external_group: r.external_group.trim(), user_id: r.value } : { external_group: r.external_group.trim(), role: r.value };

// The ACL mapping (C15): each group the source reports on its items maps to a project role or
// one member; an item no mapping reaches stays admin-only. The editor lists every reported group
// with its item count (S1), warns about unmapped ones, about `*` (every item, every group) and
// about SharePoint sharing links (`link_scope:`). A network folder's group is `folder:/path` and
// may be typed for a folder not synced yet (S2). Saving replaces the whole list (PUT).
export function AclEditor({ projectId, source }: { projectId: string; source: DataSource }) {
  const t = useTranslations("DataSources.acl");
  const tState = useTranslations("State");
  const report = useReportError();
  const { role } = useAccess(projectId);
  const admin = hasRole(role, "admin");
  const canChange = useCanChangeSources(projectId);
  const mappings = useAclMappings(projectId, source.id);
  const groups = useAclGroups(projectId, source.id, admin);
  const members = useMembers(projectId);
  const put = usePutAclMappings(projectId, source.id);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (mappings.isPending) return <p className="text-muted-foreground">{tState("loading")}</p>;
  if (mappings.isError) return <QueryError error={mappings.error} />;
  const current = rows ?? mappings.data.map(toRow);
  const edit = (next: Row[]) => {
    setRows(next);
    setError(null);
  };
  const add = (external_group = "") => edit([...current, { external_group, target: "role", value: "analyst" }]);
  const patch = (k: number, change: Partial<Row>) => edit(current.map((r, i) => (i === k ? { ...r, ...change } : r)));
  const wildcard = current.some((r) => r.external_group.trim() === WILDCARD);

  function save() {
    if (current.some((r) => !r.external_group.trim() || !r.value)) {
      setError(t("rowIncomplete"));
      return;
    }
    put.mutate(current.map(toBody), {
      onSuccess: () => {
        setRows(null);
        toast.success(t("saved"));
      },
      onError: report,
    });
  }

  return (
    <div className="flex flex-col gap-4" data-testid="data-source-acl">
      <p className="text-sm text-muted-foreground">{t(`intro.${source.kind}`)}</p>
      {wildcard && (
        <p className="flex items-center gap-2 rounded-md border border-destructive p-3 text-sm text-destructive" role="alert" data-testid="acl-wildcard-warning">
          <TriangleAlertIcon className="size-4 shrink-0" aria-hidden />
          {t("wildcardWarning")}
        </p>
      )}
      {admin && groups.isError && <QueryError error={groups.error} compact />}
      {admin && groups.data && (
        <section className="flex flex-col gap-2" data-testid="acl-groups">
          <h3 className="font-medium">{t("reported")}</h3>
          {groups.data.unmapped > 0 && (
            <p className="flex items-center gap-2 text-sm text-destructive" role="status" data-testid="acl-unmapped">
              <TriangleAlertIcon className="size-4 shrink-0" aria-hidden />
              {t("unmapped", { count: groups.data.unmapped })}
            </p>
          )}
          {groups.data.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("noGroups")}</p>
          ) : (
            <ScrollTable label={t("reported")}>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("group")}</TableHead>
                  <TableHead className="text-right">{t("items")}</TableHead>
                  <TableHead>{t("mapped")}</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {groups.data.data.map((g) => (
                  <TableRow key={g.external_group} data-testid="acl-group">
                    <TableCell className="font-mono text-sm">
                      {g.external_group}
                      {g.external_group.startsWith("link_scope:") && (
                        <span className="block font-sans text-xs text-muted-foreground">{t("linkScopeHint")}</span>
                      )}
                    </TableCell>
                    <TableCell className="text-right font-mono">{g.items}</TableCell>
                    <TableCell>{g.mapped ? <Badge variant="secondary">{t("yes")}</Badge> : <Badge variant="destructive">{t("no")}</Badge>}</TableCell>
                    <TableCell>
                      {!g.mapped && canChange && (
                        <Button variant="outline" size="sm" onClick={() => add(g.external_group)} data-testid="acl-group-map">
                          {t("map")}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </ScrollTable>
          )}
        </section>
      )}
      <section className="flex flex-col gap-2">
        <h3 className="font-medium">{t("mappings")}</h3>
        {current.length === 0 && <p className="text-sm text-muted-foreground">{t("noMappings")}</p>}
        {current.map((row, k) => (
          <div key={k} className="grid gap-2 md:grid-cols-[1fr_9rem_1fr_auto]" data-testid="acl-row">
            <Input
              aria-label={t("group")}
              className="font-mono"
              value={row.external_group}
              placeholder={source.kind === "fs" ? "folder:/policies" : "group:Finance"}
              disabled={!canChange}
              onChange={(e) => patch(k, { external_group: e.target.value })}
            />
            <select
              aria-label={t("target")}
              className={SELECT}
              value={row.target}
              disabled={!canChange}
              onChange={(e) => patch(k, { target: e.target.value as Row["target"], value: e.target.value === "role" ? "analyst" : "" })}
            >
              <option value="role">{t("targets.role")}</option>
              <option value="user">{t("targets.user")}</option>
            </select>
            <select aria-label={t("value")} className={SELECT} value={row.value} disabled={!canChange} onChange={(e) => patch(k, { value: e.target.value })}>
              {row.target === "role" ? (
                ROLES.map((r) => (
                  <option key={r} value={r}>
                    {t(`roles.${r}`)}
                  </option>
                ))
              ) : (
                <>
                  <option value="">{t("pickMember")}</option>
                  {(members.data ?? []).map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {`${m.full_name} · ${m.email}`}
                    </option>
                  ))}
                </>
              )}
            </select>
            <Button variant="outline" size="sm" disabled={!canChange} onClick={() => edit(current.filter((_, i) => i !== k))} aria-label={t("remove")}>
              {t("remove")}
            </Button>
          </div>
        ))}
        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <SourceAdminGate projectId={projectId}>
            <Button variant="outline" onClick={() => add()} data-testid="acl-add" data-write="">
              {t("add")}
            </Button>
          </SourceAdminGate>
          <SourceAdminGate projectId={projectId}>
            <Button onClick={save} disabled={rows === null || put.isPending} data-testid="acl-save" data-write="">
              {t("save")}
            </Button>
          </SourceAdminGate>
          {rows !== null && (
            <Button variant="ghost" onClick={() => {
                setRows(null);
                setError(null);
              }}>
              {t("discard")}
            </Button>
          )}
        </div>
      </section>
    </div>
  );
}
