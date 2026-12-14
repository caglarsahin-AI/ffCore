// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import { errorMessageKey } from "@/lib/api/errors";
import { NAV_GROUPS, canOpen, itemForPath } from "@/lib/navigation";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 16-3-2: the Data sources screen. The list shows each source's kind, state, schedule and last
// error; adding is a project admin's (others see it disabled with the reason). The source page
// syncs now (a developer may), deletes past the limit only for an admin after a confirmation
// naming the limit and what the last refused run saw, lists runs and items, and edits the ACL
// mapping with every reported group, an unmapped warning and a `*` warning.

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

const CODES = {
  data_source_key_taken: "dataSourceKeyTaken",
  data_source_has_items: "dataSourceHasItems",
  sync_running: "syncRunning",
  force_prune_requires_full: "forcePruneRequiresFull",
  source_kind_unavailable: "sourceKindUnavailable",
  path_outside_base: "pathOutsideBase",
  config_invalid: "configInvalid",
  secret_required: "secretRequired",
  acl_mapping_user_not_member: "aclMappingUserNotMember",
  item_path_missing: "itemPathMissing",
  prune_refused: "pruneRefused",
  schedule_invalid: "scheduleInvalid",
  fs_source_superadmin_only: "fsSourceSuperadminOnly",
  knowledge_base_has_sources: "knowledgeBaseHasSources",
  queue_unavailable: "queueUnavailable",
  run_abandoned: "runAbandoned",
  run_timeout: "runTimeout",
  item_timeout: "itemTimeout",
  listing_failed: "listingFailed",
  count_failed: "countFailed",
  prsim_requires_ner: "prsimRequiresNer",
} as const;

function stubDetail(over: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: {
      data: [
        { external_group: "group:Finance", items: 40, mapped: true },
        { external_group: "group:Legal", items: 12, mapped: false },
        { external_group: "link_scope:organization", items: 3, mapped: false },
      ],
      unmapped: 2,
      wildcard: false,
    },
    "GET /api/v1/projects/p1/members": { data: [] },
    ...extra,
  });
}

describe("test_16_3_2_data_sources", () => {
  it("opens the screen to developers and up, in the build group, and names every 16 code", () => {
    const entry = itemForPath("/data-sources/d1");
    expect(entry?.key).toBe("dataSources");
    expect(entry?.ready).toBe(true);
    expect(NAV_GROUPS.find((g) => g.key === "build")?.items.map((i) => i.key)).toContain("dataSources");
    expect(canOpen(entry!, "analyst", false)).toBe(false);
    expect(canOpen(entry!, "developer", false)).toBe(true);
    for (const [code, key] of Object.entries(CODES)) {
      expect(errorMessageKey(code), code).toBe(key);
      expect((en.Errors as Record<string, string>)[key], key).toBeTruthy();
      expect((tr.Errors as Record<string, string>)[key], key).toBeTruthy();
    }
  });

  it("lists sources with kind, state and schedule; adding is an admin's", async () => {
    stubApi({
      [`GET ${DS}`]: {
        data: [source(), source({ id: "d2", key: "dosyalar", name: "Files", kind: "fs", deployment: null, status: "paused" })],
      },
    });
    renderGov("developer", "edit", <DataSourcesPage />);
    const row = await screen.findByTestId("data-source-politikalar");
    expect(row.textContent).toContain("Confluence");
    expect(row.textContent).toContain("Server / Data Center");
    expect(row.textContent).toContain("Daily at 02:00 UTC");
    expect(within(screen.getByTestId("data-source-dosyalar")).getByTestId("data-source-state").textContent).toBe("Paused");
    const add = screen.getByTestId("primary-action") as HTMLButtonElement;
    expect(add.disabled).toBe(true);
    expect(add.closest("[data-needs-role]")?.getAttribute("title")).toMatch(/Only a project admin/);
  });

  it("lets a developer sync now but not delete past the limit", async () => {
    const api = stubDetail({}, { [`POST ${DS}/d1/sync`]: run({ status: "queued" }) });
    renderGov("developer", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-sync-now"));
    await waitFor(() => expect(api.some((c) => c.method === "POST" && c.path === `${DS}/d1/sync`)).toBe(true));
    const sent = api.find((c) => c.method === "POST" && c.path === `${DS}/d1/sync`);
    expect(sent?.body).toEqual({ layer: "raw", mode: "delta", force_prune: false });
    fireEvent.change(screen.getByLabelText("Run"), { target: { value: "full" } });
    expect(screen.queryByLabelText("Delete past the limit")).toBeNull();
    // A developer never asks for the reported groups (a project admin's read, S1).
    expect(api.some((c) => c.path === `${DS}/d1/acl-groups`)).toBe(false);
  });

  it("asks an admin to confirm a forced delete with the limit and the last refused run", async () => {
    const refused = run({
      id: "r2",
      prune_decision: "prune_refused",
      count_before: 100,
      count_after: 70,
      errors: [{ code: "prune_refused", detail: "30 deletions over the limit: ratio 0.4286 > 0.2; count 70" }],
    });
    const api = stubDetail({}, { [`GET ${DS}/d1/runs`]: { data: [refused] }, [`POST ${DS}/d1/sync`]: run({ status: "queued" }) });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.change(await screen.findByLabelText("Run"), { target: { value: "full" } });
    fireEvent.click(screen.getByLabelText("Delete past the limit"));
    fireEvent.click(screen.getByTestId("data-source-sync-force"));
    const dialog = await screen.findByTestId("force-prune-dialog");
    expect(dialog.textContent).toContain("0.2");
    expect(within(dialog).getByTestId("force-prune-last").textContent).toBe("30 deletions over the limit: ratio 0.4286 > 0.2; count 70");
    expect(api.some((c) => c.method === "POST" && c.path === `${DS}/d1/sync`)).toBe(false);
    fireEvent.click(within(dialog).getByTestId("force-prune-confirm"));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "POST" && c.path === `${DS}/d1/sync`);
      expect(sent?.body).toEqual({ layer: "raw", mode: "full", force_prune: true });
    });
  });

  it("shows a refused prune and a run's errors in the run list", async () => {
    stubDetail(
      {},
      {
        [`GET ${DS}/d1/runs`]: {
          data: [run({ prune_decision: "prune_refused", errors: [{ code: "item_path_missing", external_id: "d1:i9", detail: "parent f-x" }] })],
        },
      },
    );
    renderGov("developer", "edit", <DataSourcePage />);
    const decision = await screen.findByTestId("run-prune-decision");
    expect(decision.textContent).toContain("Deletion refused: over the limit");
    expect(decision.className).toContain("text-destructive");
    fireEvent.click(within(screen.getByTestId("data-source-runs")).getByRole("button", { name: "1" }));
    expect(screen.getByTestId("data-source-run-errors").textContent).toMatch(/folder of a file could not be told[\s\S]*item_path_missing · d1:i9 · parent f-x/);
  });

  it("edits the ACL mapping from the reported groups and warns about unmapped groups and *", async () => {
    const api = stubDetail({}, { [`PUT ${DS}/d1/acl-mappings`]: (call: { body: { mappings: unknown[] } }) => ({ data: call.body.mappings.map((m, k) => mapping({ id: `m${k}`, ...(m as object) })) }) });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Permissions" }));
    expect((await screen.findByTestId("acl-unmapped")).textContent).toMatch(/2 groups are not mapped/);
    const groups = screen.getAllByTestId("acl-group");
    expect(groups).toHaveLength(3);
    expect(groups[2].textContent).toMatch(/sharing link/);
    fireEvent.click(within(groups[1]).getByTestId("acl-group-map"));
    expect(screen.getAllByTestId("acl-row")).toHaveLength(2);
    fireEvent.click(screen.getByTestId("acl-add"));
    const rows = screen.getAllByTestId("acl-row");
    fireEvent.change(within(rows[2]).getByLabelText("Group"), { target: { value: "*" } });
    expect(screen.getByTestId("acl-wildcard-warning")).toBeTruthy();
    fireEvent.click(screen.getByTestId("acl-save"));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "PUT");
      expect(sent?.body).toEqual({
        mappings: [
          { external_group: "group:Finance", role: "analyst" },
          { external_group: "group:Legal", role: "analyst" },
          { external_group: "*", role: "analyst" },
        ],
      });
    });
  });

  it("puts each wide table in a named region a keyboard can scroll (axe scrollable-region-focusable)", async () => {
    // e2e 16-3-2 on a phone width: the runs table scrolled sideways in a container no key reached.
    stubDetail();
    renderGov("admin", "edit", <DataSourcePage />);
    const runs = await screen.findByRole("region", { name: "Runs" });
    expect(runs.getAttribute("tabindex")).toBe("0");
    expect(within(runs).getByTestId("data-source-runs")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Items" }));
    const items = await screen.findByRole("region", { name: "Items" });
    expect(items.getAttribute("tabindex")).toBe("0");
    expect(within(items).getByTestId("data-source-items")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Permissions" }));
    const groups = await screen.findByRole("region", { name: en.DataSources.acl.reported });
    expect(groups.getAttribute("tabindex")).toBe("0");
  });

  it("leaves a network folder's empty include list to the API default (every file)", async () => {
    // e2e 16-3-2 (B-16-0074): `include_globs: []` selects no file of a network folder.
    const api = stubApi({
      [`GET ${DS}`]: { data: [] },
      [`POST ${DS}`]: source({ kind: "fs", deployment: null }),
      "GET /api/v1/projects/p1/knowledge-bases": { data: [{ id: "kb1", key: "kb", name: "KB" }] },
    });
    renderGov("admin", "edit", <DataSourcesPage />, { superadmin: true });
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("data-source-form");
    fireEvent.change(within(form).getByLabelText("Key"), { target: { value: "klasor" } });
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Folder" } });
    await within(form).findByRole("option", { name: "KB" });
    fireEvent.change(within(form).getByLabelText("Knowledge base"), { target: { value: "kb1" } });
    fireEvent.change(within(form).getByLabelText("Kind"), { target: { value: "fs" } });
    fireEvent.change(within(form).getByLabelText("Folder", { exact: true }), { target: { value: "ornek" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "POST" && c.path === DS);
      expect((sent?.body as { config: unknown } | undefined)?.config).toEqual({ root: "ornek", exclude_globs: [] });
    });
  });

  it("sends only re-entered credentials when a source is changed", async () => {
    const api = stubDetail({}, { [`PATCH ${DS}/d1`]: source({ name: "Policies 2" }), "GET /api/v1/projects/p1/knowledge-bases": { data: [] } });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    expect(within(form).getByTestId("data-source-secret-kept")).toBeTruthy();
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Policies 2" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "PATCH");
      expect(sent?.body).toMatchObject({ name: "Policies 2", clear_prune_max_ratio: true });
      expect(sent?.body).not.toHaveProperty("secret");
    });
  });
});
