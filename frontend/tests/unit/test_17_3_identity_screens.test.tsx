// @vitest-environment jsdom
// 17-3 (K-17-0020): sign-in with the organisation account, the callback page, the forced and
// voluntary password change, the `user` role, the users and identity screens' building blocks.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MappingTable } from "@/components/identity/mapping-table";
import { LoginCallback } from "@/components/login-callback";
import { LoginForm } from "@/components/login-form";
import { PasswordForm } from "@/components/password-form";
import { ImportReportView } from "@/components/users/import-report";
import { ASSIGNABLE_ROLES } from "@/lib/access";
import { errorMessageKey } from "@/lib/api/errors";
import { canOpen, itemForPath, sessionRedirect, visibleGroups } from "@/lib/navigation";
import { callbackBody } from "@/lib/oidc-callback";
import messages from "@/messages/en.json";

const replace = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh, push: vi.fn() }),
  usePathname: () => "/login",
}));

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  replace.mockReset();
  refresh.mockReset();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function withIntl(ui: React.ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );
}

type MeLike = Parameters<typeof sessionRedirect>[0];
const me = (over: { role?: string; superadmin?: boolean; mustChange?: boolean; source?: string } = {}) =>
  ({
    user: {
      id: "u1",
      email: "a@example.org",
      full_name: "A",
      is_superadmin: over.superadmin ?? false,
      must_change_password: over.mustChange ?? false,
      auth_source: over.source ?? "local",
    },
    role: over.role ?? "analyst",
    access: "edit",
    memberships: [],
  }) as unknown as MeLike;

describe("test_17_3_navigation_and_roles", () => {
  it("opens the users screen and adds the identity screen for superadmins only", () => {
    const users = itemForPath("/users")!;
    expect(users.ready).toBe(true);
    const identity = itemForPath("/identity")!;
    expect(identity.ready).toBe(true);
    expect(canOpen(identity, "admin", false)).toBe(false);
    expect(canOpen(identity, "admin", true)).toBe(true);
    const keys = visibleGroups("admin", true).flatMap((g) => g.items.map((i) => i.key));
    expect(keys).toEqual(expect.arrayContaining(["users", "identity"]));
  });

  it("sends a forced password change first, a `user` member to the chat, others nowhere", () => {
    expect(sessionRedirect(me({ mustChange: true }), "console")).toBe("/account/password");
    expect(sessionRedirect(me({ mustChange: true }), "chat")).toBe("/account/password");
    expect(sessionRedirect(me({ role: "user" }), "console")).toBe("/chat");
    expect(sessionRedirect(me({ role: "user" }), "chat")).toBeNull();
    expect(sessionRedirect(me({ role: "user", superadmin: true }), "console")).toBeNull();
    expect(sessionRedirect(me({ role: "admin" }), "console")).toBeNull();
  });

  it("offers the user role when adding members and mappings", () => {
    expect(ASSIGNABLE_ROLES).toEqual(expect.arrayContaining(["user", "analyst", "admin"]));
    expect(ASSIGNABLE_ROLES).not.toContain("developer");
  });

  it("maps every 17 error code to its own message", () => {
    for (const code of [
      "identity_provider_unavailable",
      "identity_provider_misconfigured",
      "identity_conflict",
      "user_inactive",
      "identity_email_unverified",
      "identity_email_missing",
      "default_project_missing",
      "external_identity",
      "password_unchanged",
      "password_change_required",
      "oidc_state_invalid",
      "oidc_code_invalid",
      "oidc_token_invalid",
      "oidc_audience_invalid",
      "oidc_token_expired",
      "oidc_nonce_mismatch",
      "oidc_idp_error",
      "oidc_disabled",
      "groups_claim_overflow",
      "identity_provider_not_configured",
      "identity_provider_disabled",
      "mapping_exists",
      "external_group_invalid",
      "import_too_large",
      "import_encoding",
      "import_header_invalid",
      "import_too_many_rows",
    ]) {
      expect(errorMessageKey(code), code).not.toBe("unexpected");
    }
  });
});

describe("test_17_3_callback_body", () => {
  it("takes code+state, or the provider's error+state, and nothing else", () => {
    expect(callbackBody(new URLSearchParams("code=c1&state=s1"))).toEqual({ code: "c1", state: "s1" });
    expect(
      callbackBody(new URLSearchParams("error=access_denied&error_description=No&state=s1")),
    ).toEqual({ error: "access_denied", error_description: "No", state: "s1" });
    expect(callbackBody(new URLSearchParams("error=access_denied&state=s1"))).toEqual({
      error: "access_denied",
      state: "s1",
    });
    expect(callbackBody(new URLSearchParams("code=c1"))).toBeNull();
    expect(callbackBody(new URLSearchParams("state=s1"))).toBeNull();
    expect(callbackBody(new URLSearchParams(""))).toBeNull();
    // a description longer than the API accepts is cut by nobody: the body is refused as a whole
    expect(callbackBody(new URLSearchParams(`error=x&state=s&error_description=${"d".repeat(300)}`))).toBeNull();
  });
});

describe("test_17_3_login_form", () => {
  it("shows the organisation button only when OIDC is on", () => {
    withIntl(<LoginForm next="/overview" providers={{ local: true, ldap: false, oidc: true }} />);
    const button = screen.getByTestId("login-oidc");
    expect(button.getAttribute("href")).toBe("/api/v1/auth/oidc/start");
    expect(screen.getByLabelText(messages.Login.email)).toBeTruthy();
  });

  it("has no organisation button without OIDC", () => {
    withIntl(<LoginForm next="/overview" providers={{ local: true, ldap: false, oidc: false }} />);
    expect(screen.queryByTestId("login-oidc")).toBeNull();
  });

  it("accepts a directory user name when LDAP is on (no email check)", async () => {
    fetchMock.mockResolvedValue(json(200, { user: { id: "u1" }, role: "analyst", memberships: [] }));
    withIntl(<LoginForm next="/overview" providers={{ local: false, ldap: true, oidc: false }} />);
    fireEvent.change(screen.getByLabelText(messages.Login.identifier), { target: { value: "jdoe" } });
    fireEvent.change(screen.getByLabelText(messages.Login.password), { target: { value: "secret" } });
    fireEvent.submit(screen.getByTestId("login-form"));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/auth/login");
    expect(JSON.parse(init.body)).toEqual({ email: "jdoe", password: "secret" });
  });

  it("keeps a recovery form for the local superadmin when no form is announced", () => {
    withIntl(<LoginForm next="/overview" providers={{ local: false, ldap: false, oidc: true }} />);
    expect(screen.queryByTestId("login-form")).toBeNull();
    fireEvent.click(screen.getByTestId("login-show-local"));
    expect(screen.getByTestId("login-form")).toBeTruthy();
  });
});

describe("test_17_3_login_callback", () => {
  it("posts code and state from the console origin and goes home", async () => {
    fetchMock.mockResolvedValue(
      json(200, {
        user: { id: "u1", is_superadmin: false, must_change_password: false },
        role: "user",
        access: "read",
        memberships: [{ project_id: "p1", project_key: "a", role: "user", access: "read" }],
      }),
    );
    withIntl(<LoginCallback query="code=c1&state=s1" />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/chat"));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/auth/oidc/callback");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ code: "c1", state: "s1" });
  });

  it("reports the provider's refusal to the backend and shows a clear message", async () => {
    fetchMock.mockResolvedValue(
      json(400, { error: { message: "x", type: "invalid_request_error", code: "oidc_idp_error" } }),
    );
    withIntl(<LoginCallback query="error=access_denied&state=s1" />);
    expect(await screen.findByTestId("login-callback-error")).toBeTruthy();
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ error: "access_denied", state: "s1" });
    expect(replace).not.toHaveBeenCalled();
    expect(screen.getByTestId("login-callback-error").textContent).toContain(messages.Errors.oidcIdpError);
  });

  it("refuses a malformed callback address without calling the backend", async () => {
    withIntl(<LoginCallback query="state=s1" />);
    expect(await screen.findByTestId("login-callback-error")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("test_17_3_password_form", () => {
  it("checks length and confirmation before calling the API", async () => {
    withIntl(<PasswordForm forced />);
    fireEvent.change(screen.getByLabelText(messages.Password.current), { target: { value: "temporary-0001" } });
    fireEvent.change(screen.getByLabelText(messages.Password.new), { target: { value: "short" } });
    fireEvent.change(screen.getByLabelText(messages.Password.confirm), { target: { value: "short" } });
    fireEvent.submit(screen.getByTestId("password-form"));
    expect(await screen.findByText(messages.Password.tooShort)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(messages.Password.new), { target: { value: "a-long-new-password-1" } });
    fireEvent.change(screen.getByLabelText(messages.Password.confirm), { target: { value: "a-long-new-password-2" } });
    fireEvent.submit(screen.getByTestId("password-form"));
    expect(await screen.findByText(messages.Password.mismatch)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("changes the password, then the session is fresh", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    withIntl(<PasswordForm forced />);
    fireEvent.change(screen.getByLabelText(messages.Password.current), { target: { value: "temporary-0001" } });
    fireEvent.change(screen.getByLabelText(messages.Password.new), { target: { value: "a-long-new-password-1" } });
    fireEvent.change(screen.getByLabelText(messages.Password.confirm), { target: { value: "a-long-new-password-1" } });
    fireEvent.submit(screen.getByTestId("password-form"));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/auth/password");
    expect(JSON.parse(init.body)).toEqual({
      current_password: "temporary-0001",
      new_password: "a-long-new-password-1",
    });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });
});

describe("test_17_3_mapping_table", () => {
  // e2e r1 (axe on a phone width): the read-only list on the identity screen scrolls sideways and
  // has nothing focusable inside, so its scroll container must take the keyboard focus itself.
  it("is a labelled, focusable scroll region even without a remove button", () => {
    withIntl(
      <MappingTable
        showProject
        rows={[
          {
            id: "m1",
            project_id: "p1",
            project_key: "alpha",
            provider: "oidc",
            external_group: "ffcore-chat",
            role: "user",
            access: "read",
            created_by: "u1",
            created_at: "2026-11-24T00:00:00Z",
          },
        ]}
      />,
    );
    const region = screen.getByRole("region", { name: messages.Mappings.title });
    expect(region.getAttribute("tabindex")).toBe("0");
    expect(region.querySelector("table")).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });
});

describe("test_17_3_import_report", () => {
  it("lists refused rows with their line numbers and shows temporary passwords once", () => {
    withIntl(
      <ImportReportView
        report={{
          dry_run: false,
          summary: { create: 1, update: 0, error: 1 },
          rows: [
            { line: 2, email: "new@example.org", action: "create", code: null, temporary_password: "Tmp-pass-0001" },
            { line: 3, email: "bad", action: "error", code: "invalid_email", temporary_password: null },
          ],
        }}
      />,
    );
    expect(screen.getByTestId("import-row-3").textContent).toContain("3");
    expect(screen.getByTestId("import-row-3").textContent).toContain("invalid_email");
    expect(screen.getByTestId("import-row-2").textContent).toContain("Tmp-pass-0001");
    expect(screen.getByTestId("import-passwords-once")).toBeTruthy();
  });
});
