import { backendUrl } from "@/lib/backend";
import type { SignInProviders } from "@/lib/api/identity-queries";

// 17-3: what the login screen offers (GET /auth/providers, no authentication, flags only).
// null when the backend cannot answer: the page then says so and still shows the form (an
// outage is never shown as "no sign-in method"; the form reports the real error on submit).
export async function signInProviders(): Promise<SignInProviders | null> {
  try {
    const response = await fetch(`${backendUrl()}/api/v1/auth/providers`, { cache: "no-store" });
    if (!response.ok) return null;
    const body = (await response.json()) as Partial<SignInProviders>;
    if (typeof body.local !== "boolean" || typeof body.ldap !== "boolean" || typeof body.oidc !== "boolean") {
      return null;
    }
    return { local: body.local, ldap: body.ldap, oidc: body.oidc };
  } catch {
    return null;
  }
}
