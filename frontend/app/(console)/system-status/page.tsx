import { getTranslations } from "next-intl/server";

import { InstallationView } from "@/components/installation-view";
import { ReadinessView } from "@/components/readiness-view";
import { Screen } from "@/components/screen";
import { StatusPage } from "@/components/status-page";
import { backendUrl } from "@/lib/backend";
import { canOpen, itemForPath } from "@/lib/navigation";
import { readReadiness } from "@/lib/readiness";
import { getSession } from "@/lib/session";

// Installation (10-7, before: System status; the address stays): readiness, then what is installed.
// Readiness (K-10bp-0002 D1) is rendered on the server behind the console sign-in, reading
// /readyz from the backend's internal address. No browser route to /readyz: its detail names model
// paths. The role is checked here, before the backend is read, not only by the client RouteGuard.
export const dynamic = "force-dynamic";

export default async function SystemStatusPage() {
  const session = await getSession();
  const item = itemForPath("/system-status");
  // The console layout already sent signed-out users to /login; anything else is not allowed here.
  if (session.status !== "signedIn" || !item || !canOpen(item, session.me.role, session.me.user.is_superadmin)) {
    return <StatusPage kind="forbidden" />;
  }
  const t = await getTranslations("SystemStatus");
  const readiness = await readReadiness(backendUrl());
  return (
    <Screen title={t("title")} description={t("description")}>
      <div className="flex flex-col gap-10">
        <section className="flex flex-col gap-3" aria-labelledby="readiness-title">
          <h2 id="readiness-title" className="text-lg font-semibold">
            {t("sectionTitle")}
          </h2>
          <ReadinessView readiness={readiness} />
        </section>
        <InstallationView />
      </div>
    </Screen>
  );
}
