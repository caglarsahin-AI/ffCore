import { redirect } from "next/navigation";

import { AuthShell } from "@/components/auth-shell";
import { PasswordForm } from "@/components/password-form";
import { getSession } from "@/lib/session";

// 17-3 (K-17-0020 S3): the password screen, outside the console so a temporary password holds
// the session here (the console and chat layouts send it here first). Local accounts only: an
// organisation account's password is the directory's (the backend answers 400 external_identity).
export default async function PasswordPage() {
  const session = await getSession();
  if (session.status === "signedOut") redirect("/login?next=/account/password");
  if (session.status === "unavailable") redirect("/");
  if ((session.me.user.auth_source ?? "local") !== "local") redirect("/");
  return (
    <AuthShell>
      <PasswordForm forced={Boolean(session.me.user.must_change_password)} />
    </AuthShell>
  );
}
