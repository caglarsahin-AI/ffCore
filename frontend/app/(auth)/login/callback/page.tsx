import { AuthShell } from "@/components/auth-shell";
import { LoginCallback } from "@/components/login-callback";

// 17-3: OIDC_REDIRECT_URL (docs/kimlik.md "OIDC"). The query is handed to the client component
// as it came; it decides what may be posted (lib/oidc-callback.ts).
export default async function LoginCallbackPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(await searchParams)) {
    if (typeof value === "string") params.append(key, value);
    else if (Array.isArray(value)) for (const item of value) params.append(key, item);
  }
  return (
    <AuthShell>
      <LoginCallback query={params.toString()} />
    </AuthShell>
  );
}
