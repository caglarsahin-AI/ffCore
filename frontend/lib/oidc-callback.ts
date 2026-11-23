// 17-3: what the console's /login/callback page sends to POST /auth/oidc/callback. The provider
// answers with `code` + `state`, or with its `error` (RFC 6749 4.1.2.1) + `state`; anything else
// (no state, both, a description longer than the API takes) is refused as a whole, never cut.
export type CallbackBody =
  | { code: string; state: string }
  | { error: string; error_description?: string; state: string };

const MAX_DESCRIPTION = 256;
const MAX_ERROR = 64;

export function callbackBody(params: URLSearchParams): CallbackBody | null {
  const state = params.get("state");
  const code = params.get("code");
  const error = params.get("error");
  const description = params.get("error_description");
  if (!state) return null;
  if (code && !error) return { code, state };
  if (error && !code) {
    if (error.length > MAX_ERROR) return null;
    if (description === null) return { error, state };
    if (description.length > MAX_DESCRIPTION) return null;
    return { error, error_description: description, state };
  }
  return null;
}
