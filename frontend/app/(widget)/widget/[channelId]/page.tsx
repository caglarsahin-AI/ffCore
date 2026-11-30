import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getLocale } from "next-intl/server";

import { WidgetApp, WidgetOff } from "@/components/widget/widget-app";
import { isLocale } from "@/i18n/locales";
import type { WidgetEmbed } from "@/lib/api/channels-queries";
import { backendUrl } from "@/lib/backend";
import { widgetChannelId } from "@/lib/widget-frame";

export const dynamic = "force-dynamic";

async function loadEmbed(channelId: string): Promise<WidgetEmbed | null> {
  const response = await fetch(`${backendUrl()}/api/v1/widget/${channelId}/embed`, { cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`widget embed answered ${response.status}`);
  return (await response.json()) as WidgetEmbed;
}

// The page inside the widget's iframe (15-1). Served by FFCore itself, so it loads nothing from
// another address (airgap); its frame-ancestors header comes from middleware.ts. The language is
// the embed tag's `data-lang` (the iframe gets no console cookie), else the default.
export default async function WidgetPage({
  params,
  searchParams,
}: {
  params: Promise<{ channelId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { channelId } = await params;
  const query = await searchParams;
  if (!widgetChannelId(`/widget/${channelId}`)) notFound();
  const embed = await loadEmbed(channelId);
  if (!embed) notFound();
  const lang = typeof query.lang === "string" && isLocale(query.lang) ? query.lang : await getLocale();
  const theme = typeof query.theme === "string" ? query.theme : null;
  const messages = (await import(`../../../../messages/${lang}.json`)).default;
  return (
    <NextIntlClientProvider locale={lang} messages={messages}>
      {embed.status === "active" ? (
        <WidgetApp embed={embed} theme={theme} />
      ) : (
        <WidgetOff />
      )}
    </NextIntlClientProvider>
  );
}
