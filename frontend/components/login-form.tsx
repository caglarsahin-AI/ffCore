"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { z } from "zod";

import { useReportError } from "@/components/use-report-error";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api/client";
import { errorMessageKey } from "@/lib/api/errors";
import type { SignInProviders } from "@/lib/api/identity-queries";
import type { components } from "@/lib/api/schema";

type LoginRequest = components["schemas"]["LoginRequest"];

// Sign-in refusals shown on the form itself (a toast would vanish before it is read). The same
// one 401 for a wrong email, user name or password: the form never says which field was wrong.
const FORM_CODES = new Set([
  "invalid_credentials",
  "identity_provider_unavailable",
  "identity_conflict",
  "user_inactive",
  "local_login_disabled",
  "identity_email_missing",
  "default_project_missing",
]);

// POST /auth/login (03a; 17 routes directory accounts on the same form): the backend sets the
// HttpOnly session cookie. `providers` is GET /auth/providers (17): the organisation button when
// OIDC is on; with LDAP on the field also takes a directory user name (K-17-0020 S5). When no
// form is announced (LOCAL_LOGIN=off, no LDAP) the local superadmin's recovery form stays one
// click away. `next` is already checked by safeNext (same-origin path) on the server.
export function LoginForm({ next, providers }: { next: string; providers: SignInProviders }) {
  const t = useTranslations("Login");
  const [showForm, setShowForm] = useState(providers.local || providers.ldap);

  return (
    <div className="flex flex-col gap-4">
      {providers.oidc && (
        // A full navigation to the backend's redirect (it sets the ffcore_oidc cookie and sends
        // the browser to the provider), not a console page: <Link> would try a client route.
        // eslint-disable-next-line @next/next/no-html-link-for-pages
        <a
          href="/api/v1/auth/oidc/start"
          className={buttonVariants({ variant: "default" })}
          data-testid="login-oidc"
        >
          {t("oidc")}
        </a>
      )}
      {providers.oidc && showForm && (
        <p className="text-center text-sm text-muted-foreground" aria-hidden>
          {t("or")}
        </p>
      )}
      {showForm ? (
        <PasswordSignIn next={next} directory={providers.ldap} primary={!providers.oidc} />
      ) : (
        <div className="flex flex-col gap-2">
          {!providers.oidc && <p className="text-sm text-muted-foreground">{t("noMethod")}</p>}
          <Button variant="ghost" size="sm" onClick={() => setShowForm(true)} data-testid="login-show-local">
            {t("showLocal")}
          </Button>
        </div>
      )}
    </div>
  );
}

function PasswordSignIn({ next, directory, primary }: { next: string; directory: boolean; primary: boolean }) {
  const t = useTranslations("Login");
  const tErrors = useTranslations("Errors");
  const router = useRouter();
  const report = useReportError();
  const [errors, setErrors] = useState<{ email?: string; password?: string; form?: string }>({});
  const [pending, setPending] = useState(false);

  const identifier = directory
    ? z.string().trim().min(1, t("identifierRequired"))
    : z.email(t("emailInvalid"));
  const schema = z.object({ email: identifier, password: z.string().min(1, t("passwordRequired")) });

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const parsed = schema.safeParse({ email: form.get("email"), password: form.get("password") });
    if (!parsed.success) {
      const fields = z.flattenError(parsed.error).fieldErrors;
      setErrors({ email: fields.email?.[0], password: fields.password?.[0] });
      return;
    }
    setErrors({});
    setPending(true);
    try {
      await api("POST", "/api/v1/auth/login", parsed.data satisfies LoginRequest);
      router.replace(next);
      router.refresh();
    } catch (error) {
      setPending(false);
      if (error instanceof ApiError && FORM_CODES.has(error.code)) {
        setErrors({ form: tErrors(errorMessageKey(error.code) as "invalidCredentials") });
      } else {
        report(error);
      }
    }
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={onSubmit} noValidate data-testid="login-form">
      <div className="flex flex-col gap-2">
        <Label htmlFor="email">{directory ? t("identifier") : t("email")}</Label>
        <Input
          id="email"
          name="email"
          type={directory ? "text" : "email"}
          autoComplete="username"
          aria-invalid={Boolean(errors.email)}
          aria-describedby={errors.email ? "email-error" : undefined}
        />
        {errors.email && (
          <p id="email-error" className="text-sm text-destructive">
            {errors.email}
          </p>
        )}
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="password">{t("password")}</Label>
        <Input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          aria-invalid={Boolean(errors.password)}
          aria-describedby={errors.password ? "password-error" : undefined}
        />
        {errors.password && (
          <p id="password-error" className="text-sm text-destructive">
            {errors.password}
          </p>
        )}
      </div>
      {errors.form && (
        <p role="alert" className="text-sm text-destructive" data-testid="login-error">
          {errors.form}
        </p>
      )}
      <Button type="submit" variant={primary ? "default" : "outline"} disabled={pending}>
        {t("submit")}
      </Button>
    </form>
  );
}
