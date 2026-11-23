"use client";

import { Trash2Icon } from "lucide-react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { WriteGate } from "@/components/write-gate";
import type { Mapping } from "@/lib/api/identity-queries";

// Group mappings (17-1): group → role and access in a project. `onRemove` only where the caller
// may change them (the project's own settings); the identity screen lists all, read only.
export function MappingTable({
  rows,
  showProject,
  projectId,
  onRemove,
}: {
  rows: Mapping[];
  showProject: boolean;
  projectId?: string;
  onRemove?: (mapping: Mapping) => void;
}) {
  const t = useTranslations("Mappings");
  const tIdentity = useTranslations("Identity");
  const tAccess = useTranslations("Access");
  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            {showProject && <TableHead>{tIdentity("project")}</TableHead>}
            <TableHead>{t("provider")}</TableHead>
            <TableHead>{t("group")}</TableHead>
            <TableHead>{t("role")}</TableHead>
            <TableHead>{t("access")}</TableHead>
            {onRemove && (
              <TableHead>
                <span className="sr-only">{t("remove")}</span>
              </TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((mapping) => (
            <TableRow key={mapping.id} data-testid={`mapping-${mapping.external_group}`}>
              {showProject && <TableCell>{mapping.project_key}</TableCell>}
              <TableCell>{t(`providers.${mapping.provider}`)}</TableCell>
              <TableCell className="break-all">
                <code>{mapping.external_group}</code>
              </TableCell>
              <TableCell>{tAccess(`roles.${mapping.role}`)}</TableCell>
              <TableCell>{tAccess(`modes.${mapping.access}`)}</TableCell>
              {onRemove && (
                <TableCell className="text-right">
                  <WriteGate projectId={projectId}>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("remove")}
                      onClick={() => onRemove(mapping)}
                      data-testid="mapping-remove"
                    >
                      <Trash2Icon />
                    </Button>
                  </WriteGate>
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
