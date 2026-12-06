// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import { errorMessageKey } from "@/lib/api/errors";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// FOLLOWUP-273: a project admin empties a source from its page (the runbook's rollback path)
// after a confirmation that names how many items go. An active source with a schedule is
// refused before anything is sent (pause it or set it to manual); developers see the action
// disabled with the reason; an emptying run is marked in the run list.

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

function stubDetail(over: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    ...extra,
  });
}

const posted = (api: { method: string; path: string }[]) => api.some((c) => c.method === "POST" && c.path === `${DS}/d1/empty`);

describe("test_273_empty_source", () => {
  it("asks an admin to confirm with the item count, then queues the emptying run", async () => {
    const api = stubDetail({ schedule: { kind: "manual" }, items: 1234 }, { [`POST ${DS}/d1/empty`]: run({ status: "queued", empty: true, listed: 0 }) });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-empty"));
    const dialog = await screen.findByTestId("empty-source-dialog");
    expect(dialog.textContent).toContain("1,234");
    expect(dialog.textContent).toContain("Policies");
    expect(within(dialog).queryByTestId("empty-source-scheduled")).toBeNull();
    expect(posted(api)).toBe(false);
    fireEvent.click(within(dialog).getByTestId("empty-source-confirm"));
    await waitFor(() => expect(posted(api)).toBe(true));
    expect(api.find((c) => c.method === "POST" && c.path === `${DS}/d1/empty`)?.body).toBeUndefined();
  });

  it("allows a paused source whatever its schedule", async () => {
    const api = stubDetail({ status: "paused" }, { [`POST ${DS}/d1/empty`]: run({ status: "queued", empty: true }) });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-empty"));
    const dialog = await screen.findByTestId("empty-source-dialog");
    fireEvent.click(within(dialog).getByTestId("empty-source-confirm"));
    await waitFor(() => expect(posted(api)).toBe(true));
  });

  it("refuses an active scheduled source in the dialog and sends nothing", async () => {
    const api = stubDetail();
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-empty"));
    const dialog = await screen.findByTestId("empty-source-dialog");
    expect(within(dialog).getByTestId("empty-source-scheduled").textContent).toMatch(/manual/);
    const confirm = within(dialog).getByTestId("empty-source-confirm") as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.click(confirm);
    expect(posted(api)).toBe(false);
  });

  it("disables the action for a developer and while a run is active", async () => {
    stubDetail({ schedule: { kind: "manual" } });
    renderGov("developer", "edit", <DataSourcePage />);
    const button = (await screen.findByTestId("data-source-empty")) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(button.closest("[data-needs-role]")?.getAttribute("title")).toMatch(/Only a project admin/);
    cleanup();
    stubDetail({ schedule: { kind: "manual" }, active_run: { id: "r9", layer: "raw", mode: "full", status: "running" } });
    renderGov("admin", "edit", <DataSourcePage />);
    expect(((await screen.findByTestId("data-source-empty")) as HTMLButtonElement).disabled).toBe(true);
  });

  it("marks an emptying run in the run list and names the new code", async () => {
    stubDetail({}, { [`GET ${DS}/d1/runs`]: { data: [run({ id: "r5", empty: true, listed: 0, deleted: 120, count_before: 120, count_after: 0, prune_decision: "done" })] } });
    renderGov("admin", "edit", <DataSourcePage />);
    expect((await screen.findByTestId("run-empty-r5")).textContent).toBe("Emptied");
    expect(errorMessageKey("data_source_scheduled")).toBe("dataSourceScheduled");
    expect(en.Errors.dataSourceScheduled).toBeTruthy();
    expect(tr.Errors.dataSourceScheduled).toBeTruthy();
    expect(en.Errors.dataSourceHasItems).not.toMatch(/narrow/i);
  });
});
