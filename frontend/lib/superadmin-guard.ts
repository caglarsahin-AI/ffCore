import type { User } from "@/lib/api/identity-queries";

// 17-3 r2 (R-17-0019 MAJOR-1, K-17-0034 A): the same rule as api/users.py `_guard_superadmin`,
// so the users screen never offers a change the API refuses with `last_superadmin_protected`.
// GET /users lists undeleted accounts only. The server rule stays the guard; this only explains.
type GuardUser = Pick<User, "id" | "auth_source" | "is_active" | "is_superadmin" | "superadmin_access">;

export type TurnOffBlock = "self" | "last_edit_superadmin" | null;

const isWriter = (u: GuardUser) =>
  Boolean(u.is_superadmin && u.superadmin_access === "edit" && u.is_active && (u.auth_source ?? "local") === "local");

export function turnOffBlock(user: GuardUser, meId: string, users: readonly GuardUser[]): TurnOffBlock {
  if (!user.is_active) return null; // turning an account back on is always allowed
  if (user.is_superadmin && user.id === meId) return "self";
  if (isWriter(user) && !users.some((u) => u.id !== user.id && isWriter(u))) return "last_edit_superadmin";
  return null;
}
