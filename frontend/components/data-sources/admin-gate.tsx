"use client";

import { useTranslations } from "next-intl";

import { DisabledWithReason } from "@/components/disabled-with-reason";
import { useAccess } from "@/components/session-provider";
import { WriteGate } from "@/components/write-gate";
import { hasRole } from "@/lib/access";

type Gated = React.ReactElement<{ disabled?: boolean; "aria-describedby"?: string }>;

// Registering, changing, syncing a source and its ACL mapping are a project admin's (16 API
// `Admin`); developers and analysts see the control disabled with the reason. The API enforces it.
export function SourceAdminGate({ projectId, children }: { projectId: string; children: Gated }) {
  const t = useTranslations("DataSources");
  const { role } = useAccess(projectId);
  if (hasRole(role, "admin")) return <WriteGate projectId={projectId}>{children}</WriteGate>;
  return (
    <DisabledWithReason reason={t("needsAdmin")} needs="admin">
      {children}
    </DisabledWithReason>
  );
}

// Whether this user may change sources now (admin role and edit access); forms are read-only otherwise.
export function useCanChangeSources(projectId: string): boolean {
  const { role, canWrite } = useAccess(projectId);
  return hasRole(role, "admin") && canWrite;
}
