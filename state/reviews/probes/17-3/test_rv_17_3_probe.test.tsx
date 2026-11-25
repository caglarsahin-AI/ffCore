// @vitest-environment jsdom
// Reviewer probe 17-3 r1 (not on the branch); copied into frontend/tests/unit/ of the archive copy.
// A  the callback page removes code/state from the address bar before posting and never shows
//    the provider's own error text (error_description) or the backend's message.
// B  a callback with code AND error, or a duplicated state, is refused without a post.
// C  the login form: wrong password, unknown email and unknown user name are one text; the
//    backend message is never rendered.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LoginCallback } from "@/components/login-callback";
import { LoginForm } from "@/components/login-form";
import { PasswordForm } from "@/components/password-form";
import { errorMessageKey } from "@/lib/api/errors";
import messages from "@/messages/en.json";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh: vi.fn(), push: vi.fn() }),
  usePathname: () => "/login/callback",
}));

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  replace.mockReset();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const intl = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );

describe("rv_17_3_callback", () => {
  it("A: clears the address bar first and shows no provider or backend text", async () => {
    const evil = "EVIL-IDP-TEXT <img src=x onerror=alert(1)>";
    const query = new URLSearchParams({ error: "access_denied", error_description: evil, state: "s1" }).toString();
    window.history.pushState(null, "", `/login/callback?${query}`);
    let searchAtPost: string | null = null;
    fetchMock.mockImplementation(() => {
      searchAtPost = window.location.search;
      return Promise.resolve(
        json(400, { error: { code: "oidc_idp_error", type: "invalid_request_error", message: `BACKEND-MSG ${evil}` } }),
      );
    });
    const { container } = intl(<LoginCallback query={query} />);
    await waitFor(() => expect(screen.getByTestId("login-callback-error")).toBeTruthy());
    const text = container.textContent ?? "";
    console.log(`RV A url-at-post=${JSON.stringify(searchAtPost)} url-now=${JSON.stringify(window.location.search)}`);
    console.log(`RV A text=${JSON.stringify(text)}`);
    console.log(`RV A body=${fetchMock.mock.calls[0]?.[1]?.body}`);
    expect(searchAtPost).toBe("");
    expect(text).not.toContain("EVIL-IDP-TEXT");
    expect(text).not.toContain("BACKEND-MSG");
    expect(container.querySelector("img")).toBeNull();
  });

  it("A2: a code is cleared too and the post carries it", async () => {
    const query = "code=SECRET-CODE-123&state=s2";
    window.history.pushState(null, "", `/login/callback?${query}`);
    fetchMock.mockResolvedValue(
      json(200, { user: { id: "u", email: "a@x", full_name: "A", is_superadmin: false }, role: "user" }),
    );
    intl(<LoginCallback query={query} />);
    await waitFor(() => expect(replace).toHaveBeenCalled());
    console.log(`RV A2 url-now=${JSON.stringify(window.location.href)} replace=${JSON.stringify(replace.mock.calls)}`);
    expect(window.location.href).not.toContain("SECRET-CODE");
  });

  it.each([
    ["code+error", "code=c&error=access_denied&state=s"],
    ["no state", "code=c"],
    ["long description", `error=x&state=s&error_description=${"a".repeat(257)}`],
    ["two states", "code=c&state=s1&state=s2"],
    ["two codes", "code=c1&code=c2&state=s"],
  ])("B: %s", async (name, query) => {
    window.history.pushState(null, "", `/login/callback?${query}`);
    fetchMock.mockResolvedValue(json(200, {}));
    intl(<LoginCallback query={query} />);
    await new Promise((r) => setTimeout(r, 30));
    const posted = fetchMock.mock.calls.length;
    const body = fetchMock.mock.calls[0]?.[1]?.body ?? null;
    console.log(`RV B ${name}: posted=${posted} body=${body}`);
  });
});

describe("rv_17_3_login_form", () => {
  it("C: one text for every refused credential, never the backend message", async () => {
    const seen: Record<string, string> = {};
    const answers: [string, number, string][] = [
      ["wrong-password", 401, "invalid_credentials"],
      ["unknown-email", 401, "invalid_credentials"],
      ["inactive (right password)", 403, "user_inactive"],
      ["provider down", 503, "identity_provider_unavailable"],
      ["local login off", 403, "local_login_disabled"],
    ];
    for (const [label, status, code] of answers) {
      fetchMock.mockResolvedValueOnce(json(status, { error: { code, type: "x", message: `BACKEND-${code}` } }));
      const { container, unmount } = intl(
        <LoginForm next="/" providers={{ local: true, ldap: true, oidc: false }} />,
      );
      fireEvent.change(container.querySelector("#email")!, { target: { value: "someone" } });
      fireEvent.change(container.querySelector("#password")!, { target: { value: "pw" } });
      fireEvent.submit(screen.getByTestId("login-form"));
      await new Promise((r) => setTimeout(r, 30));
      const shown = screen.queryByTestId("login-error")?.textContent ?? "(no form text: toast/report)";
      seen[label] = shown;
      expect(container.textContent ?? "").not.toContain("BACKEND-");
      unmount();
    }
    console.log(`RV C ${JSON.stringify(seen)}`);
    expect(seen["wrong-password"]).toBe(seen["unknown-email"]);
  });
});

describe("rv_17_3_password_form", () => {
  it("D: a wrong current password (03a 400 invalid_current_password) on the form", async () => {
    fetchMock.mockResolvedValueOnce(
      json(400, { error: { code: "invalid_current_password", type: "invalid_request_error", message: "Password is incorrect." } }),
    );
    const { container } = intl(<PasswordForm forced />);
    fireEvent.change(container.querySelector("#password-current")!, { target: { value: "temp-wrong" } });
    fireEvent.change(container.querySelector("#password-next")!, { target: { value: "a-new-password-0001" } });
    fireEvent.change(container.querySelector("#password-confirm")!, { target: { value: "a-new-password-0001" } });
    fireEvent.submit(screen.getByTestId("password-form"));
    await new Promise((r) => setTimeout(r, 30));
    const shown = screen.queryByTestId("password-error")?.textContent ?? null;
    console.log(`RV D form-text=${JSON.stringify(shown)} mapped=${errorMessageKey("invalid_current_password")} local_login_disabled=${errorMessageKey("local_login_disabled")}`);
  });
});
