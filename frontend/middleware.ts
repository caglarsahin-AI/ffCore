import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { backendUrl } from "@/lib/backend";
import { NO_FRAMING, widgetFrameAncestors, widgetPathPolicy } from "@/lib/widget-frame";

// 15-1: the widget page's `frame-ancestors` comes from its channel's allowed origins (the browser
// enforces it; a meta tag cannot). The channel's public embed setup is read from the backend on
// every request (no cache: a changed list or a disabled channel applies at once). Any failure
// refuses framing; nothing here lets a page through by default (ARCH-06).
export async function middleware(request: NextRequest) {
  const response = NextResponse.next();
  const path = widgetPathPolicy(request.nextUrl.pathname);
  if ("policy" in path) {
    response.headers.set("Content-Security-Policy", path.policy);
    return response;
  }
  const { channelId } = path;
  let policy = NO_FRAMING;
  try {
    const answer = await fetch(`${backendUrl()}/api/v1/widget/${channelId}/embed`, { cache: "no-store" });
    policy = answer.ok ? widgetFrameAncestors(await answer.json()) : NO_FRAMING;
  } catch {
    policy = NO_FRAMING;
  }
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: ["/widget/:path*"],
  // Node runtime: FFCORE_BACKEND_URL is read at request time like the server components do.
  runtime: "nodejs",
};
