// Who may frame a page (15-1, K-15-0001 karar 4, fail-closed). The widget page may be framed by its
// channel's allowed origins only; every other console page by nobody. Pure functions, so the
// middleware and next.config.ts share them and Vitest checks them.

const CHANNEL_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// One exact origin, as the backend stores it (channels/origins.py); anything else is dropped.
const ORIGIN = /^https?:\/\/[a-z0-9.-]+(:\d{1,5})?$/;

export const NO_FRAMING = "frame-ancestors 'none'";

export function widgetChannelId(pathname: string): string | null {
  const match = /^\/widget\/([^/]+)\/?$/.exec(pathname);
  return match && CHANNEL_ID.test(match[1]) ? match[1] : null;
}

// r1 NOTE-1: a /widget/ path that is no channel page gets NO_FRAMING (fail-closed); a channel
// page needs its embed setup first.
export function widgetPathPolicy(pathname: string): { channelId: string } | { policy: string } {
  const channelId = widgetChannelId(pathname);
  return channelId ? { channelId } : { policy: NO_FRAMING };
}

// The CSP for the widget page from the embed answer; no usable origin or a channel that is not
// active: framing refused ('none'), never a wildcard.
export function widgetFrameAncestors(embed: { status?: string; allowed_origins?: unknown } | null): string {
  if (!embed || embed.status !== "active" || !Array.isArray(embed.allowed_origins)) return NO_FRAMING;
  const origins = embed.allowed_origins.filter((o): o is string => typeof o === "string" && ORIGIN.test(o));
  return origins.length ? `frame-ancestors ${origins.join(" ")}` : NO_FRAMING;
}

// next.config.ts headers(): every path except the widget page itself refuses framing.
export const CONSOLE_FRAME_HEADERS = [
  {
    source: "/((?!widget/).*)",
    headers: [
      { key: "Content-Security-Policy", value: NO_FRAMING },
      { key: "X-Frame-Options", value: "DENY" },
    ],
  },
];
