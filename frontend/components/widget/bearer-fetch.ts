// The widget's session is a bearer token held in memory (no cookie: a third-party iframe gets
// none, and SameSite=Strict keeps the console's own cookie out, C6). The 11 chat components call
// `fetch` for the same-origin /api/v1 paths; inside the widget page only, this wrapper adds the
// `Authorization` header to exactly those calls. Other URLs pass through untouched.

export type SessionToken = () => string | null;

function isApiPath(input: RequestInfo | URL, origin: string): boolean {
  const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
  try {
    const url = new URL(raw, origin);
    return url.origin === origin && url.pathname.startsWith("/api/v1/");
  } catch {
    return false;
  }
}

export function bearerFetch(base: typeof fetch, token: SessionToken, origin: string): typeof fetch {
  return (input, init) => {
    const current = token();
    if (!current || !isApiPath(input, origin)) return base(input, init);
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
    headers.set("authorization", `Bearer ${current}`);
    return base(input, { ...init, headers, credentials: "omit" });
  };
}
