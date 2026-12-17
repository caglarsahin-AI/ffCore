"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import { QueryError } from "@/components/screen";
import { Badge } from "@/components/ui/badge";
import { useInstallation } from "@/lib/api/installation-queries";
import type { VectorStoreState } from "@/lib/api/installation-queries";
import { isUnauthenticated } from "@/lib/login-redirect";

// Product names, the same in every language.
export const PRODUCTS = {
  ffcore: "FFCore",
  postgres: "PostgreSQL",
  pgvector: "PostgreSQL (pgvector)",
  qdrant: "Qdrant",
  redis: "Redis",
  litellm: "LiteLLM",
  langfuse: "Langfuse",
} as const;

export function VectorStoreStatus({ store }: { store: VectorStoreState }) {
  const t = useTranslations("Installation");
  return (
    <span className="flex flex-wrap items-center gap-2" data-testid="store-status" data-status={store.ok ? "ok" : "failed"}>
      <Badge variant={store.ok ? "secondary" : "destructive"}>{store.ok ? t("storeOk") : t("storeFailed")}</Badge>
      {store.code && <span className="font-mono text-sm text-muted-foreground">{store.code}</span>}
    </span>
  );
}

// Providers screen (10-7): the store the installation really uses. Read only, because a provider
// record never decides it (VECTOR_BACKEND does).
export function VectorStoreInUse() {
  const t = useTranslations("Installation");
  const tState = useTranslations("State");
  const query = useInstallation();
  return (
    <section
      className="flex flex-col gap-2 rounded-xl border bg-card p-4"
      aria-labelledby="vector-store-in-use-title"
      data-testid="vector-store-in-use"
    >
      <h2 id="vector-store-in-use-title" className="text-sm font-medium">
        {t("storeTitle")}
      </h2>
      {query.isSuccess ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-medium">{PRODUCTS[query.data.vector_store.backend]}</span>
          <VectorStoreStatus store={query.data.vector_store} />
        </div>
      ) : query.isError && !isUnauthenticated(query.error) ? (
        <QueryError error={query.error} compact />
      ) : (
        <p className="text-sm text-muted-foreground">{tState("loading")}</p>
      )}
      <p className="text-sm text-muted-foreground">
        {t("storeScope")}{" "}
        <Link href="/system-status" className="text-foreground underline underline-offset-4">
          {t("openPage")}
        </Link>
      </p>
    </section>
  );
}
