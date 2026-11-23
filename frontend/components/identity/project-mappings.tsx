"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { MappingTable } from "@/components/identity/mapping-table";
import { EmptyState, QueryError } from "@/components/screen";
import { useAccess } from "@/components/session-provider";
import { useReportError } from "@/components/use-report-error";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { WriteGate } from "@/components/write-gate";
import { ACCESS_MODES, ASSIGNABLE_ROLES } from "@/lib/access";
import type { AccessMode, Role } from "@/lib/access";
import { useAddMapping, useProjectMappings, useRemoveMapping } from "@/lib/api/identity-queries";

const SELECT = "rounded-md border border-input bg-background px-2 py-1.5 text-sm text-foreground disabled:opacity-50";
const PROVIDERS = ["ldap", "oidc"] as const;

// 17-3 (K-17-0020 S1): the Identity section of the project settings. The project admin maps
// groups of the organisation's directory or identity provider to a role in this project;
// members get it at their next sign-in. Hand-given memberships are never touched (17-1 S2).
export function ProjectMappings({ projectId }: { projectId: string }) {
  const t = useTranslations("Mappings");
  const tAccess = useTranslations("Access");
  const ids = useId();
  const { canWrite } = useAccess(projectId);
  const mappings = useProjectMappings(projectId);
  const add = useAddMapping(projectId);
  const remove = useRemoveMapping(projectId);
  const report = useReportError();
  const [provider, setProvider] = useState<(typeof PROVIDERS)[number]>("ldap");
  const [group, setGroup] = useState("");
  const [role, setRole] = useState<Role>("user");
  const [access, setAccess] = useState<AccessMode>("read");

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!group.trim()) return;
    add.mutate(
      { provider, external_group: group.trim(), role, access },
      { onSuccess: () => setGroup(""), onError: report },
    );
  };

  return (
    <section className="flex flex-col gap-4" aria-labelledby={`${ids}-title`} data-testid="identity-mappings">
      <div className="flex flex-col gap-1">
        <h2 id={`${ids}-title`} className="font-medium">
          {t("title")}
        </h2>
        <p className="text-sm text-muted-foreground">{t("intro")}</p>
      </div>
      <form className="flex flex-wrap items-end gap-3" onSubmit={submit}>
        <fieldset disabled={!canWrite} className="contents">
          <div className="flex flex-col gap-1">
            <Label htmlFor={`${ids}-provider`}>{t("provider")}</Label>
            <select
              id={`${ids}-provider`}
              className={SELECT}
              value={provider}
              onChange={(event) => setProvider(event.target.value as (typeof PROVIDERS)[number])}
              data-testid="mapping-provider"
            >
              {PROVIDERS.map((name) => (
                <option key={name} value={name}>
                  {t(`providers.${name}`)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex min-w-48 flex-1 flex-col gap-1">
            <Label htmlFor={`${ids}-group`}>{t("group")}</Label>
            <Input
              id={`${ids}-group`}
              value={group}
              maxLength={1024}
              onChange={(event) => setGroup(event.target.value)}
              aria-describedby={`${ids}-group-hint`}
              data-testid="mapping-group"
            />
            <p id={`${ids}-group-hint`} className="text-xs text-muted-foreground">
              {t("groupHint")}
            </p>
          </div>
          <div className="flex flex-col gap-1">
            <Label htmlFor={`${ids}-role`}>{t("role")}</Label>
            <select
              id={`${ids}-role`}
              className={SELECT}
              value={role}
              onChange={(event) => setRole(event.target.value as Role)}
              data-testid="mapping-role"
            >
              {ASSIGNABLE_ROLES.map((name) => (
                <option key={name} value={name}>
                  {tAccess(`roles.${name}`)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <Label htmlFor={`${ids}-access`}>{t("access")}</Label>
            <select
              id={`${ids}-access`}
              className={SELECT}
              value={access}
              onChange={(event) => setAccess(event.target.value as AccessMode)}
              data-testid="mapping-access"
            >
              {ACCESS_MODES.map((mode) => (
                <option key={mode} value={mode}>
                  {tAccess(`modes.${mode}`)}
                </option>
              ))}
            </select>
          </div>
        </fieldset>
        <WriteGate projectId={projectId}>
          <Button type="submit" disabled={add.isPending || !group.trim()} data-testid="mapping-add">
            {t("add")}
          </Button>
        </WriteGate>
      </form>
      {mappings.isPending ? null : mappings.isError ? (
        <QueryError error={mappings.error} />
      ) : (
        <>
          <p className="text-sm text-muted-foreground" data-testid="mapping-affected">
            {t("affected", { count: mappings.data.affected_members })}
          </p>
          {mappings.data.data.length === 0 ? (
            <EmptyState title={t("emptyTitle")} body={t("emptyBody")} />
          ) : (
            <MappingTable
              rows={mappings.data.data}
              showProject={false}
              projectId={projectId}
              onRemove={(mapping) => remove.mutate(mapping.id, { onError: report })}
            />
          )}
        </>
      )}
    </section>
  );
}
