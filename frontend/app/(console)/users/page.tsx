"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { ListState, Screen } from "@/components/screen";
import { useReportError } from "@/components/use-report-error";
import { useSession } from "@/components/session-provider";
import { CopyButton } from "@/components/users/copy-button";
import { ImportPanel } from "@/components/users/import-panel";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { WriteGate } from "@/components/write-gate";
import { useIdentityProviders, useUpdateUser, useUserList } from "@/lib/api/identity-queries";
import type { User } from "@/lib/api/identity-queries";
import { turnOffBlock, type TurnOffBlock } from "@/lib/superadmin-guard";

type Source = "local" | "ldap" | "oidc";
type Pending = { kind: "link"; user: User; to: "ldap" | "oidc" } | { kind: "unlink"; user: User } | null;

// 17-3 (brief 17 "Kullanıcılar"): every account with its sign-in source, last sign-in and
// state. Superadmin only (GET /users); writes need superadmin edit (WriteGate). Linking deletes
// the local password; taking a link back returns a temporary password once (17-1 S1).
export default function UsersPage() {
  const t = useTranslations("Users");
  const users = useUserList();
  const providers = useIdentityProviders();
  const update = useUpdateUser();
  const report = useReportError();
  const { me } = useSession();
  const [pending, setPending] = useState<Pending>(null);
  const [temporary, setTemporary] = useState<{ email: string; password: string } | null>(null);

  const enabled = (name: "ldap" | "oidc") =>
    providers.data?.providers.some((p) => p.provider === name && p.enabled && !p.code) ?? false;

  const confirm = () => {
    if (!pending) return;
    const { user } = pending;
    const body = pending.kind === "link" ? { auth_source: pending.to } : { auth_source: "local" as const };
    setPending(null);
    update.mutate(
      { id: user.id, body },
      {
        onSuccess: (changed) => {
          if (changed.temporary_password) setTemporary({ email: changed.email, password: changed.temporary_password });
        },
        onError: report,
      },
    );
  };

  return (
    <Screen title={t("title")} description={t("description")}>
      <ImportPanel />
      <ListState query={users} empty={{ title: t("emptyTitle"), body: t("emptyBody") }}>
        {(rows) => (
          <div className="overflow-x-auto">
            <Table data-testid="users-table">
              <TableHeader>
                <TableRow>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("source")}</TableHead>
                  <TableHead>{t("lastLogin")}</TableHead>
                  <TableHead>{t("statusLabel")}</TableHead>
                  <TableHead>{t("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((user) => (
                  <UserRow
                    key={user.id}
                    user={user}
                    canLink={{ ldap: enabled("ldap"), oidc: enabled("oidc") }}
                    block={turnOffBlock(user, me.user.id, rows)}
                    onLink={(to) => setPending({ kind: "link", user, to })}
                    onUnlink={() => setPending({ kind: "unlink", user })}
                    onToggle={() =>
                      update.mutate({ id: user.id, body: { is_active: !user.is_active } }, { onError: report })
                    }
                  />
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </ListState>

      <AlertDialog open={pending !== null} onOpenChange={(open) => !open && setPending(null)}>
        <AlertDialogContent data-testid="user-action-dialog">
          <AlertDialogTitle>
            {pending?.kind === "link"
              ? t("linkTitle", { email: pending.user.email })
              : t("unlinkTitle", { email: pending?.user.email ?? "" })}
          </AlertDialogTitle>
          <AlertDialogDescription>{pending?.kind === "link" ? t("linkBody") : t("unlinkBody")}</AlertDialogDescription>
          <AlertDialogFooter>
            <Button variant="outline" onClick={() => setPending(null)} autoFocus>
              {t("cancel")}
            </Button>
            {pending?.kind === "link" ? (
              <Button variant="destructive" onClick={confirm} data-testid="user-link-confirm">
                {t("linkConfirm")}
              </Button>
            ) : (
              <Button onClick={confirm} data-testid="user-unlink-confirm">
                {t("unlinkConfirm")}
              </Button>
            )}
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={temporary !== null} onOpenChange={() => undefined}>
        {temporary && (
          <AlertDialogContent data-testid="user-temporary-password">
            <AlertDialogTitle>{t("temporaryTitle")}</AlertDialogTitle>
            <AlertDialogDescription>{t("temporaryBody")}</AlertDialogDescription>
            <p className="break-all text-sm">{temporary.email}</p>
            <code className="select-all break-all rounded-md border p-2 text-sm">{temporary.password}</code>
            <div>
              <CopyButton value={temporary.password} testId="user-temporary-password-copy" />
            </div>
            <AlertDialogFooter>
              <Button onClick={() => setTemporary(null)} data-testid="user-temporary-password-done">
                {t("done")}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        )}
      </AlertDialog>
    </Screen>
  );
}

function UserRow({
  user,
  canLink,
  onLink,
  onUnlink,
  onToggle,
  block,
}: {
  user: User;
  canLink: { ldap: boolean; oidc: boolean };
  block: TurnOffBlock;
  onLink: (to: "ldap" | "oidc") => void;
  onUnlink: () => void;
  onToggle: () => void;
}) {
  const t = useTranslations("Users");
  const format = useFormatter();
  const source: Source = user.auth_source ?? "local";
  return (
    <TableRow data-testid={`user-${user.email}`}>
      <TableCell>
        <div className="flex flex-col">
          <span>{user.full_name}</span>
          <span className="break-all text-xs text-muted-foreground">{user.email}</span>
        </div>
      </TableCell>
      <TableCell>
        <Badge variant={source === "local" ? "outline" : "secondary"} data-testid="user-source">
          {t(`sources.${source}`)}
        </Badge>
      </TableCell>
      <TableCell className="text-sm">
        {user.last_login_at ? format.dateTime(new Date(user.last_login_at), { dateStyle: "medium", timeStyle: "short" }) : t("never")}
      </TableCell>
      <TableCell>
        <span data-testid="user-status" className={user.is_active ? undefined : "text-muted-foreground"}>
          {user.is_active ? t("status.active") : t("status.inactive")}
        </span>
      </TableCell>
      <TableCell>
        <div className="flex flex-wrap items-center gap-2">
          {/* r2 (K-17-0034 A): your own account and the last writer cannot be turned off; the
              API refuses it too (409 last_superadmin_protected), the screen says why first. */}
          <WriteGate>
            <Button
              variant="outline"
              size="sm"
              onClick={onToggle}
              disabled={block !== null}
              aria-describedby={block ? `user-active-why-${user.id}` : undefined}
              data-testid="user-active"
            >
              {user.is_active ? t("turnOff") : t("turnOn")}
            </Button>
          </WriteGate>
          {block && (
            <span id={`user-active-why-${user.id}`} className="text-xs text-muted-foreground" data-testid="user-active-why">
              {t(`turnOffBlocked.${block}`)}
            </span>
          )}
          {source === "local" && !user.is_superadmin && canLink.oidc && (
            <WriteGate>
              <Button variant="ghost" size="sm" onClick={() => onLink("oidc")} data-testid="user-link-oidc">
                {t("linkOidc")}
              </Button>
            </WriteGate>
          )}
          {source === "local" && !user.is_superadmin && canLink.ldap && (
            <WriteGate>
              <Button variant="ghost" size="sm" onClick={() => onLink("ldap")} data-testid="user-link-ldap">
                {t("linkLdap")}
              </Button>
            </WriteGate>
          )}
          {source !== "local" && (
            <WriteGate>
              <Button variant="ghost" size="sm" onClick={onUnlink} data-testid="user-unlink">
                {t("unlink")}
              </Button>
            </WriteGate>
          )}
        </div>
      </TableCell>
    </TableRow>
  );
}
