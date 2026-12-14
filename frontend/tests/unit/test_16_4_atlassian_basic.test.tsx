// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { json, renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 16-4 (FOLLOWUP-277): a Server / Data Center source signs in with a personal access token or a
// user name and password. The method is an explicit choice; only its own fields are sent, the
// stored one is read from the masked field names, and changing it makes new credentials mandatory.

vi.mock("next/navigation", () => ({
  useParams: () => ({ sourceId: "d1" }),
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/data-sources/d1",
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const T = en.DataSources.form;
const BASIC = { username: "***", password: "***" };

type Form = ReturnType<typeof within>;
const field = (form: Form, label: string) => form.getByLabelText(label, { exact: true }) as HTMLInputElement;
const type = (form: Form, label: string, value: string) => fireEvent.change(field(form, label), { target: { value } });
const save = (form: Form) => fireEvent.click(form.getByRole("button", { name: T.save }));
const method = (form: Form) => field(form, "Sign-in method");

async function addForm(kind: "confluence" | "jira" | "sharepoint" = "confluence") {
  const api = stubApi({
    [`GET ${DS}`]: { data: [] },
    [`POST ${DS}`]: source({ kind }),
    "GET /api/v1/projects/p1/knowledge-bases": { data: [{ id: "kb1", key: "kb", name: "KB" }] },
  });
  renderGov("admin", "edit", <DataSourcesPage />);
  fireEvent.click(await screen.findByTestId("primary-action"));
  const form = within(await screen.findByTestId("data-source-form"));
  type(form, "Key", "wiki");
  type(form, "Name", "Wiki");
  await form.findByRole("option", { name: "KB" });
  type(form, "Knowledge base", "kb1");
  type(form, "Kind", kind);
  if (kind !== "sharepoint") type(form, "Address", "https://wiki.example.internal");
  return { api, form };
}

async function editForm(over: Record<string, unknown> = {}, patch: unknown = source(over), locale: "en" | "tr" = "en") {
  const api = stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
    [`PATCH ${DS}/d1`]: patch,
  });
  renderGov("admin", "edit", <DataSourcePage />, { locale });
  fireEvent.click(await screen.findByTestId("data-source-edit"));
  return { api, form: within(await screen.findByTestId("data-source-form")) };
}

type Api = ReturnType<typeof stubApi>;
async function sentBody(api: Api, verb: "POST" | "PATCH") {
  await waitFor(() => expect(api.some((c) => c.method === verb)).toBe(true));
  return api.find((c) => c.method === verb)!.body as Record<string, unknown>;
}
const refusedHere = async (form: Form, api: Api, verb: "POST" | "PATCH") => {
  expect((await form.findByRole("alert")).textContent).toBe(T.secretRequired);
  expect(api.some((c) => c.method === verb)).toBe(false);
};

describe("test_16_4_atlassian_basic", () => {
  it.each(["confluence", "jira"] as const)("offers both methods for a %s server source, the token first, and sends only the token", async (kind) => {
    const { api, form } = await addForm(kind);
    expect(method(form).value).toBe("token");
    expect(within(method(form)).getAllByRole("option").map((o) => o.textContent)).toEqual(["Personal access token", "User name and password"]);
    expect(form.queryByLabelText("User name")).toBeNull();
    expect(form.queryByLabelText("Password")).toBeNull();
    type(form, T.token, "pat-1");
    save(form);
    expect(await sentBody(api, "POST")).toMatchObject({ kind, deployment: "server", secret: { token: "pat-1" } });
  });

  it.each(["confluence", "jira"] as const)("sends a %s user name trimmed and the password exactly as typed, without a token", async (kind) => {
    const { api, form } = await addForm(kind);
    type(form, T.token, "pat-1");
    type(form, "Sign-in method", "basic");
    expect(form.queryByLabelText(T.token)).toBeNull();
    type(form, "User name", "  svc-wiki ");
    type(form, "Password", "  şifre Ğ1 ");
    save(form);
    expect((await sentBody(api, "POST")).secret).toEqual({ username: "svc-wiki", password: "  şifre Ğ1 " });
  });

  it("hides the password and keeps the browser from filling either field", async () => {
    const { form } = await addForm();
    type(form, "Sign-in method", "basic");
    expect(field(form, "Password").type).toBe("password");
    expect(field(form, "Password").autocomplete).toBe("new-password");
    expect(field(form, "User name").type).toBe("text");
    expect(field(form, "User name").autocomplete).toBe("off");
  });

  it.each([
    ["User name", "Password"],
    ["Password", "User name"],
  ])("does not save with only the %s", async (filled) => {
    const { api, form } = await addForm();
    type(form, "Sign-in method", "basic");
    type(form, filled, "x");
    save(form);
    await refusedHere(form, api, "POST");
  });

  it("does not send values typed for one method under the other", async () => {
    const { api, form } = await addForm();
    type(form, "Sign-in method", "basic");
    type(form, "User name", "svc");
    type(form, "Password", "pw");
    type(form, "Sign-in method", "token");
    expect(field(form, T.token).value).toBe("");
    save(form);
    await refusedHere(form, api, "POST");
    type(form, T.token, "pat-2");
    save(form);
    expect((await sentBody(api, "POST")).secret).toEqual({ token: "pat-2" });
  });

  it("leaves Cloud and SharePoint without a method choice", async () => {
    const cloud = await addForm();
    type(cloud.form, "Sign-in method", "basic");
    type(cloud.form, "Deployment", "cloud");
    expect(cloud.form.queryByLabelText("Sign-in method")).toBeNull();
    type(cloud.form, T.email, "a@example.org");
    type(cloud.form, T.api_token, "api-1");
    save(cloud.form);
    expect((await sentBody(cloud.api, "POST")).secret).toEqual({ email: "a@example.org", api_token: "api-1" });
    cleanup();
    const { api, form } = await addForm("sharepoint");
    expect(form.queryByLabelText("Sign-in method")).toBeNull();
    type(form, T.tenant_id, "t");
    type(form, T.client_id, "c");
    type(form, T.client_secret, "s");
    save(form);
    expect((await sentBody(api, "POST")).secret).toEqual({ tenant_id: "t", client_id: "c", client_secret: "s" });
  });

  it.each([
    ["token", { token: "***" }],
    ["basic", BASIC],
  ])("shows the stored method (%s) when editing and sends no credentials while nothing changed", async (stored, secret) => {
    const { api, form } = await editForm({ secret });
    expect(method(form).value).toBe(stored);
    expect(form.getByTestId("data-source-secret-kept")).toBeTruthy();
    // The mask is never put in a field, so it can never be sent back as a credential.
    for (const label of stored === "basic" ? ["User name", "Password"] : [T.token]) expect(field(form, label).value).toBe("");
    type(form, "Name", "Policies 2");
    save(form);
    const body = await sentBody(api, "PATCH");
    expect(body.name).toBe("Policies 2");
    expect(body).not.toHaveProperty("secret");
  });

  it("asks for new credentials once the stored method is changed", async () => {
    const { api, form } = await editForm();
    type(form, "Sign-in method", "basic");
    expect(form.queryByTestId("data-source-secret-kept")).toBeNull();
    save(form);
    await refusedHere(form, api, "PATCH");
    type(form, "User name", "svc");
    type(form, "Password", "pw");
    save(form);
    expect((await sentBody(api, "PATCH")).secret).toEqual({ username: "svc", password: "pw" });
  });

  it("returns to the kept credentials when the stored method is chosen again", async () => {
    const { api, form } = await editForm({ secret: BASIC });
    type(form, "Sign-in method", "token");
    type(form, T.token, "pat-3");
    type(form, T.token, "");
    save(form);
    await refusedHere(form, api, "PATCH");
    type(form, T.token, "pat-3");
    type(form, "Sign-in method", "basic");
    expect(form.getByTestId("data-source-secret-kept")).toBeTruthy();
    expect(form.queryByRole("alert")).toBeNull();
    save(form);
    expect(await sentBody(api, "PATCH")).not.toHaveProperty("secret");
  });

  it.each(["en", "tr"] as const)("says in %s that a new address needs the credentials again", async (lang) => {
    const M = { en, tr }[lang];
    const L = M.DataSources.form;
    const { api, form } = await editForm(
      { secret: BASIC },
      json({ error: { code: "secret_required", type: "invalid_request_error", message: "API TEXT" } }, 422),
      lang,
    );
    type(form, L.base_url, "https://wiki2.example.internal");
    fireEvent.click(form.getByRole("button", { name: L.save }));
    expect(await sentBody(api, "PATCH")).not.toHaveProperty("secret");
    const alert = await form.findByRole("alert");
    expect(screen.getByTestId("data-source-secret").contains(alert)).toBe(true);
    expect(alert.textContent).toBe(L.secretMoved);
    // Not at the same time: "the saved credentials are kept".
    expect(form.queryByTestId("data-source-secret-kept")).toBeNull();
  });

  it("saves the new address once the credentials are entered again", async () => {
    const { api, form } = await editForm({ secret: BASIC });
    type(form, "Address", "https://wiki2.example.internal");
    type(form, "User name", "svc");
    type(form, "Password", "pw");
    save(form);
    const body = await sentBody(api, "PATCH");
    expect(body.secret).toEqual({ username: "svc", password: "pw" });
    expect(body.config).toMatchObject({ base_url: "https://wiki2.example.internal" });
  });

  it("says a password needs an https address and leaves the refusal to the API", async () => {
    const { api, form } = await editForm(
      { secret: BASIC },
      json({ error: { code: "secret_invalid", type: "invalid_request_error", message: "a password needs an https base_url" } }, 422),
    );
    type(form, "Address", "http://wiki.example.internal");
    type(form, "User name", "svc");
    type(form, "Password", "pw");
    const hint = document.getElementById(method(form).getAttribute("aria-describedby")!);
    expect(hint?.textContent).toMatch(/https/);
    save(form);
    await sentBody(api, "PATCH");
    const alert = await form.findByRole("alert");
    expect(alert.textContent).toContain(en.Errors.secretInvalid);
    expect(alert.textContent).toContain("a password needs an https base_url");
    expect(screen.getByTestId("data-source-secret").contains(alert)).toBe(true);
  });

  it("names both methods in the deployment hint, in both languages", () => {
    expect(T.deploymentHints.server).toMatch(/personal access token or a user name and password/);
    expect(tr.DataSources.form.deploymentHints.server).toMatch(/kişisel erişim belirteciyle ya da kullanıcı adı ve parolayla/);
  });
});
