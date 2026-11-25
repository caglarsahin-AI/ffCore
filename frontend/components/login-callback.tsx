"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api/client";
import { errorMessageKey } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { homePath } from "@/lib/navigation";
import { callbackBody } from "@/lib/oidc-callback";

type Me = components["schemas"]["MeResponse"];
type Failure = { message: string; code: string | null };

// 17-3: the provider sends the browser here (OIDC_REDIRECT_URL). The page posts what it got to
// POST /auth/oidc/callback from the console origin, so the SameSite=Strict session cookie is set
// on this answer (docs/kimlik.md "OIDC"). The provider's code is removed from the address bar
// at once; it is single use anyway. One post per page load (React strict mode runs effects twice).
export function LoginCallback({ query }: { query: string }) {
  const t = useTranslations("LoginCallback");
  const tErrors = useTranslations("Errors");
  const router = useRouter();
  const [failure, setFailure] = useState<Failure | null>(null);
  const sent = useRef(false);

  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    if (typeof window !== "undefined" && window.location.search) {
      window.history.replaceState(null, "", window.location.pathname);
    }
    const body = callbackBody(new URLSearchParams(query));
    if (body === null) {
      setFailure({ message: t("malformed"), code: null });
      return;
    }
    api<Me>("POST", "/api/v1/auth/oidc/callback", body)
      .then((me) => {
        if (me.user.must_change_password) return router.replace("/account/password");
        router.replace(me.role ? homePath(me.role, me.user.is_superadmin) : "/");
      })
      .catch((error: unknown) => {
        const code = error instanceof ApiError ? error.code : "network_error";
        const key = errorMessageKey(code);
        setFailure({
          message: key === "unexpected" || key === "notFound" ? tErrors("unexpected") : tErrors(key as "oidcIdpError"),
          code,
        });
      });
  }, [query, router, t, tErrors]);

  if (failure === null) {
    return (
      <div className="flex flex-col gap-2" role="status" data-testid="login-callback-working">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("working")}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4" data-testid="login-callback-error">
      <h1 className="text-2xl font-semibold">{t("failedTitle")}</h1>
      <p role="alert" className="text-sm">
        {failure.message}
      </p>
      {failure.code && (
        <p className="flex gap-2 text-xs text-muted-foreground">
          <span>{t("code")}</span>
          <code>{failure.code}</code>
        </p>
      )}
      <Link href="/login" className={buttonVariants({ variant: "outline" })} data-testid="login-callback-retry">
        {t("retry")}
      </Link>
    </div>
  );
}
