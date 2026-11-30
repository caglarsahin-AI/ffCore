"use client";

import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { XIcon } from "lucide-react";
import { useTheme } from "next-themes";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { SessionProvider } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { bearerFetch } from "@/components/widget/bearer-fetch";
import { acceptMessage, postToParent, tokenRequester } from "@/components/widget/bridge";
import type { BridgeMessage } from "@/components/widget/bridge";
import { WidgetChat } from "@/components/widget/widget-chat";
import { isUnauthenticated } from "@/lib/login-redirect";
import type { WidgetEmbed, WidgetSession } from "@/lib/api/channels-queries";

type State =
  | { phase: "closed" }
  | { phase: "connecting" }
  | { phase: "ready"; session: WidgetSession }
  | { phase: "error"; code: string };

// Codes with their own sentence; any other code is shown with the generic one and the code.
const KNOWN = new Set([
  "widget_token_provider_missing",
  "widget_token_provider_failed",
  "widget_token_timeout",
  "widget_token_invalid",
  "channel_identity_unmatched",
  "channel_not_member",
  "channel_disabled",
  "channel_rate_limited",
  "channel_backend_unavailable",
  "password_change_required",
  "widget_not_embedded",
]);
const REFRESH_BEFORE_S = 60;

async function exchange(base: typeof fetch, channelId: string, token: string): Promise<WidgetSession> {
  const response = await base("/api/v1/auth/exchange", {
    method: "POST",
    credentials: "omit",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ channel_id: channelId, token }),
  });
  const body: unknown = await response.json().catch(() => undefined);
  if (response.ok) return body as WidgetSession;
  const code = (body as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? "unexpected_response");
}

// The widget page (15-1): asks its page for an intranet token when first opened, exchanges it for
// a widget session (bearer, memory only), renews it a minute before it ends, and shows the chat.
// A refusal is shown with its code and a retry; it never falls back to anything (ARCH-06).
export function WidgetApp({ embed, theme }: { embed: WidgetEmbed; theme: string | null }) {
  const t = useTranslations("Widget");
  const { setTheme } = useTheme();
  const [state, setState] = useState<State>({ phase: "closed" });
  const session = useRef<WidgetSession | null>(null);
  const listeners = useRef(new Set<(m: BridgeMessage) => void>());
  const original = useRef<typeof fetch | null>(null);
  const opened = useRef(false);
  const parent = typeof window !== "undefined" && window.parent !== window ? window.parent : null;
  const origins = embed.allowed_origins;

  useEffect(() => {
    if (theme === "light" || theme === "dark" || theme === "system") setTheme(theme);
  }, [theme, setTheme]);

  // fetch carries the widget session's bearer to /api/v1 (bearer-fetch.ts); installed once.
  useEffect(() => {
    if (original.current) return;
    original.current = window.fetch.bind(window);
    window.fetch = bearerFetch(original.current, () => session.current?.access_token ?? null, window.location.origin);
  }, []);

  const request = useMemo(
    () =>
      tokenRequester(parent, origins, (listener) => {
        listeners.current.add(listener);
        return () => listeners.current.delete(listener);
      }),
    [parent, origins],
  );

  const connect = useCallback(async () => {
    if (!parent) {
      setState({ phase: "error", code: "widget_not_embedded" });
      return;
    }
    setState((current) => (current.phase === "ready" ? current : { phase: "connecting" }));
    try {
      const token = await request();
      const next = await exchange(original.current ?? fetch, embed.channel_id, token);
      session.current = next;
      setState({ phase: "ready", session: next });
    } catch (error) {
      session.current = null;
      setState({ phase: "error", code: error instanceof Error ? error.message : "unexpected_response" });
    }
  }, [parent, request, embed.channel_id]);

  // A minute before the session ends, a fresh token from the page (an explicit renewal).
  const readySession = state.phase === "ready" ? state.session : null;
  useEffect(() => {
    if (!readySession) return;
    const timer = setTimeout(() => void connect(), Math.max(readySession.expires_in - REFRESH_BEFORE_S, 5) * 1000);
    return () => clearTimeout(timer);
  }, [readySession, connect]);

  useEffect(() => {
    function onMessage(event: MessageEvent) {
      const message = acceptMessage(event, origins, parent);
      if (!message) return;
      for (const listener of [...listeners.current]) listener(message);
      if (message.type === "ffcore:visibility" && message.open && !opened.current) {
        opened.current = true;
        void connect();
      }
    }
    window.addEventListener("message", onMessage);
    postToParent(parent, origins, { type: "ffcore:label", open: t("open") });
    return () => window.removeEventListener("message", onMessage);
  }, [origins, parent, connect, t]);

  // Queries of the widget: no retry, and a 401 (session ended) asks for a new token, never a
  // redirect to the console's sign-in page.
  const [queries] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: (error) => isUnauthenticated(error) && void connect() }),
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
      }),
  );

  return (
    <div className="flex h-dvh flex-col overflow-hidden rounded-xl border bg-background text-foreground" data-testid="widget-app" data-phase={state.phase}>
      <header className="flex items-center gap-2 border-b px-4 py-2">
        <h1 className="flex-1 truncate font-medium" data-testid="widget-title">
          {embed.agent_name}
        </h1>
        <Button variant="ghost" size="icon-sm" aria-label={t("close")} onClick={() => postToParent(parent, origins, { type: "ffcore:close" })} data-testid="widget-close">
          <XIcon aria-hidden />
        </Button>
      </header>
      {state.phase === "ready" ? (
        <SessionProvider value={{ me: state.session.me as never, projectId: state.session.project_id }}>
          <QueryClientProvider client={queries}>
            <WidgetChat projectId={state.session.project_id} agentKey={state.session.agent_key} greeting={embed.greeting ?? null} agentName={embed.agent_name} channelId={embed.channel_id} />
          </QueryClientProvider>
        </SessionProvider>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center" aria-live="polite">
          {state.phase === "error" ? (
            <>
              <p className="text-sm text-destructive" role="alert" data-testid="widget-error" data-code={state.code}>
                {KNOWN.has(state.code) ? t(`errors.${state.code as "channel_disabled"}`) : t("errors.generic", { code: state.code })}
              </p>
              <Button variant="outline" size="sm" onClick={() => void connect()} data-testid="widget-retry">
                {t("retry")}
              </Button>
            </>
          ) : (
            <p className="text-sm text-muted-foreground" role="status" data-testid="widget-status">
              {state.phase === "connecting" ? t("connecting") : (embed.greeting ?? t("welcome", { name: embed.agent_name }))}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

// A disabled channel: the page says so (its embed setup answers status=disabled).
export function WidgetOff() {
  const t = useTranslations("Widget");
  return (
    <p className="p-6 text-center text-sm text-muted-foreground" role="status" data-testid="widget-off">
      {t("off")}
    </p>
  );
}
