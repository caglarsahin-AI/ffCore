"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useReportError } from "@/components/use-report-error";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api/client";
import { errorMessageKey } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

type PasswordChange = components["schemas"]["PasswordChangeRequest"];
const MIN_LENGTH = 12; // 03a PasswordChangeRequest.new_password
const FORM_CODES = new Set([
  "invalid_credentials",
  "invalid_current_password",
  "password_unchanged",
  "external_identity",
  "validation_error",
]);

type Field = "current" | "next" | "confirm";

// POST /auth/password (03a). `forced`: the account has a temporary password (17 import, or a
// directory link taken back) and every other call answers 403 password_change_required until
// it is changed. Afterwards the backend issues a fresh session; the entry page picks the screen.
export function PasswordForm({ forced }: { forced: boolean }) {
  const t = useTranslations("Password");
  const tErrors = useTranslations("Errors");
  const router = useRouter();
  const report = useReportError();
  const [errors, setErrors] = useState<Partial<Record<Field | "form", string>>>({});
  const [pending, setPending] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const current = String(form.get("current") ?? "");
    const next = String(form.get("next") ?? "");
    const confirm = String(form.get("confirm") ?? "");
    const found: Partial<Record<Field, string>> = {};
    if (!current) found.current = t("currentRequired");
    if (next.length < MIN_LENGTH) found.next = t("tooShort");
    else if (next !== confirm) found.confirm = t("mismatch");
    if (Object.keys(found).length) {
      setErrors(found);
      return;
    }
    setErrors({});
    setPending(true);
    try {
      await api("POST", "/api/v1/auth/password", {
        current_password: current,
        new_password: next,
      } satisfies PasswordChange);
      router.replace("/");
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

  const field = (name: Field, label: string, autoComplete: string) => (
    <div className="flex flex-col gap-2">
      <Label htmlFor={`password-${name}`}>{label}</Label>
      <Input
        id={`password-${name}`}
        name={name}
        type="password"
        autoComplete={autoComplete}
        aria-invalid={Boolean(errors[name])}
        aria-describedby={errors[name] ? `password-${name}-error` : undefined}
      />
      {errors[name] && (
        <p id={`password-${name}-error`} className="text-sm text-destructive">
          {errors[name]}
        </p>
      )}
    </div>
  );

  return (
    <form className="flex flex-col gap-4" onSubmit={onSubmit} noValidate data-testid="password-form">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{forced ? t("forcedDescription") : t("description")}</p>
      </div>
      {field("current", t("current"), "current-password")}
      {field("next", t("new"), "new-password")}
      {field("confirm", t("confirm"), "new-password")}
      {errors.form && (
        <p role="alert" className="text-sm text-destructive" data-testid="password-error">
          {errors.form}
        </p>
      )}
      <Button type="submit" disabled={pending}>
        {t("submit")}
      </Button>
    </form>
  );
}
