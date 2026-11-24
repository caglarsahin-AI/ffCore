import type { Role } from "@/lib/access";
import { hasRole } from "@/lib/access";

// Console menu: groups, screens and the minimum role per screen (brief 10, R10.5).
// Single source for menu visibility and route guarding. `ready: false` screens belong
// to later packages (10b-poc, 10c) and render an explicit "coming soon" page. `superadmin: true`
// marks tenant screens: the backend serves them only to superadmins (03a require_superadmin).
export type NavItem = { key: string; href: string; minRole: Role; ready: boolean; superadmin?: true };
export type NavGroup = { key: string; items: NavItem[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    key: "overview",
    items: [{ key: "overview", href: "/overview", minRole: "analyst", ready: true }],
  },
  {
    key: "build",
    items: [
      { key: "providers", href: "/providers", minRole: "admin", ready: true, superadmin: true },
      { key: "models", href: "/models", minRole: "admin", ready: true },
      { key: "knowledgeBases", href: "/knowledge-bases", minRole: "analyst", ready: true },
      { key: "dataSources", href: "/data-sources", minRole: "developer", ready: false },
      { key: "tools", href: "/tools", minRole: "developer", ready: true },
      { key: "mcpServers", href: "/mcp-servers", minRole: "developer", ready: true },
      { key: "agents", href: "/agents", minRole: "analyst", ready: true },
    ],
  },
  {
    key: "operate",
    items: [
      { key: "runs", href: "/runs", minRole: "analyst", ready: true },
      { key: "approvals", href: "/approvals", minRole: "analyst", ready: true },
      { key: "evaluations", href: "/evaluations", minRole: "analyst", ready: true },
      { key: "guardrails", href: "/guardrails", minRole: "developer", ready: false },
      { key: "channels", href: "/channels", minRole: "developer", ready: false },
      // 10c-2 S3: developer sees and acks alerts; rules and notification settings are admin's.
      { key: "alerts", href: "/alerts", minRole: "developer", ready: true },
      { key: "usage", href: "/usage", minRole: "admin", ready: true },
      { key: "systemStatus", href: "/system-status", minRole: "admin", ready: true },
    ],
  },
  {
    key: "admin",
    items: [
      { key: "projects", href: "/projects", minRole: "admin", ready: true },
      { key: "users", href: "/users", minRole: "admin", ready: true, superadmin: true },
      // 17-3 (K-17-0020 S1): identity providers' status and test, every group mapping.
      { key: "identity", href: "/identity", minRole: "admin", ready: true, superadmin: true },
      { key: "apiKeys", href: "/api-keys", minRole: "admin", ready: true },
      { key: "quotas", href: "/quotas", minRole: "developer", ready: true },
      { key: "audit", href: "/audit", minRole: "admin", ready: false, superadmin: true },
      // 10c-2 S1: the backend serves retention (reads too) to superadmins only.
      { key: "retention", href: "/retention", minRole: "admin", ready: true, superadmin: true },
      { key: "settings", href: "/settings", minRole: "admin", ready: true },
    ],
  },
];

export function canOpen(item: NavItem, role: Role, superadmin: boolean): boolean {
  return hasRole(role, item.minRole) && (!item.superadmin || superadmin);
}

export function visibleGroups(role: Role, superadmin: boolean): NavGroup[] {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => canOpen(item, role, superadmin)),
  })).filter((group) => group.items.length > 0);
}

// The nav item that owns a path ("/projects/42/members" → projects); null if none.
export function itemForPath(pathname: string): NavItem | null {
  for (const group of NAV_GROUPS) {
    for (const item of group.items) {
      if (pathname === item.href || pathname.startsWith(`${item.href}/`)) return item;
    }
  }
  return null;
}

// The first screen after sign-in: a `user` member has no console screen and goes to the chat
// (brief 11; the role is activated in 17); every other role to its first ready console screen.
export function homePath(role: Role, superadmin: boolean): string {
  if (role === "user" && !superadmin) return "/chat";
  const first = visibleGroups(role, superadmin)
    .flatMap((group) => group.items)
    .find((item) => item.ready);
  return first?.href ?? "/overview";
}

// 17-3: where a signed-in session must go before the requested screen. A temporary password is
// changed first (the backend answers 403 password_change_required to everything else); a `user`
// member (not a superadmin) has no console screen and is sent to the chat. null: stay.
type RedirectMe = {
  user: { is_superadmin: boolean; must_change_password?: boolean };
  role: Role | null;
};

export function sessionRedirect(me: RedirectMe, area: "console" | "chat"): string | null {
  if (me.user.must_change_password) return "/account/password";
  if (area === "console" && me.role === "user" && !me.user.is_superadmin) return "/chat";
  return null;
}
