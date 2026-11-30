"use client";

import { useTranslations } from "next-intl";

import { DisabledWithReason } from "@/components/disabled-with-reason";
import { useAccess } from "@/components/session-provider";
import { WriteGate } from "@/components/write-gate";
import { hasRole } from "@/lib/access";

type Gated = React.ReactElement<{ disabled?: boolean; "aria-describedby"?: string }>;

// Adding, changing, rotating the key and deleting a channel are a project admin's (15 API
// `Admin`: the signing key lets the intranet speak for any member); others see the control
// disabled with the reason. The API enforces it.
export function ChannelAdminGate({ projectId, children }: { projectId: string; children: Gated }) {
  const t = useTranslations("Channels");
  const { role } = useAccess(projectId);
  if (hasRole(role, "admin")) return <WriteGate projectId={projectId}>{children}</WriteGate>;
  return (
    <DisabledWithReason reason={t("needsAdmin")} needs="admin">
      {children}
    </DisabledWithReason>
  );
}
