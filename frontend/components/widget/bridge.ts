// The widget iframe's side of the page bridge (15-1, K-15-0001 karar 4). Only messages from the
// embedding window whose origin is one of the channel's allowed origins are read; everything
// else is ignored. The iframe asks its page for a fresh intranet token when it needs one (open,
// session expiry); a page without `window.FFCoreWidget.getToken` answers with an error code.

export type BridgeMessage =
  | { type: "ffcore:visibility"; open: boolean }
  | { type: "ffcore:token"; id: string; token?: string; error?: string };

export type ParentWindow = Pick<Window, "postMessage">;

// The embedding page's message, accepted only from the parent window and an allowed origin.
export function acceptMessage(
  event: Pick<MessageEvent, "origin" | "source" | "data">,
  allowedOrigins: readonly string[],
  parent: unknown,
): BridgeMessage | null {
  if (event.source !== parent || !allowedOrigins.includes(event.origin)) return null;
  const data = event.data as Partial<BridgeMessage> | null;
  if (!data || typeof data !== "object") return null;
  if (data.type === "ffcore:visibility" && typeof (data as { open?: unknown }).open === "boolean") return data as BridgeMessage;
  if (data.type === "ffcore:token" && typeof (data as { id?: unknown }).id === "string") return data as BridgeMessage;
  return null;
}

// A message to the page goes to each allowed origin by name (never "*"): the browser delivers it
// only to the one the parent actually has.
export function postToParent(parent: ParentWindow | null, allowedOrigins: readonly string[], message: Record<string, unknown>): void {
  if (!parent) return;
  for (const origin of allowedOrigins) parent.postMessage(message, origin);
}

export type TokenRequester = () => Promise<string>;

// One request at a time; the answer must carry the same id. A page that never answers is an error
// after `timeoutMs` (never an endless spinner).
export function tokenRequester(
  parent: ParentWindow | null,
  allowedOrigins: readonly string[],
  subscribe: (listener: (message: BridgeMessage) => void) => () => void,
  timeoutMs = 15000,
): TokenRequester {
  return () =>
    new Promise<string>((resolve, reject) => {
      const id = Math.random().toString(36).slice(2);
      const timer = setTimeout(() => {
        stop();
        reject(new Error("widget_token_timeout"));
      }, timeoutMs);
      const stop = subscribe((message) => {
        if (message.type !== "ffcore:token" || message.id !== id) return;
        clearTimeout(timer);
        stop();
        if (message.token) resolve(message.token);
        else reject(new Error(message.error ?? "widget_token_provider_failed"));
      });
      postToParent(parent, allowedOrigins, { type: "ffcore:token-request", id });
    });
}
