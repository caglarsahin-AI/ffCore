// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { json, renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 16-5: a schedule every 5, 10, 15 or 30 minutes; the delta mode is named "New and changed"; a
// source whose sign-in was refused says on its page and in the list that its schedule stopped,
// why, and what to do.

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

const MINUTES = { kind: "minutes", every: 10 };

function stubDetail(over: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run({ mode: "delta" })] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
    ...extra,
  });
}

async function openForm() {
  renderGov("admin", "edit", <DataSourcePage />);
  fireEvent.click(await screen.findByTestId("data-source-edit"));
  return screen.findByTestId("data-source-form");
}

const select = (form: HTMLElement, label: string) => within(form).getByLabelText(label) as HTMLSelectElement;

describe("test_16_5_minutes_schedule", () => {
  it("offers the four intervals, 15 minutes first chosen, and sends the chosen one", async () => {
    const api = stubDetail({}, { [`PATCH ${DS}/d1`]: source({ schedule: MINUTES }) });
    const form = await openForm();
    expect(within(form).queryByLabelText("Interval")).toBeNull();
    fireEvent.change(select(form, "Schedule"), { target: { value: "minutes" } });
    const every = select(form, "Interval");
    expect([...every.options].map((o) => [o.value, o.textContent])).toEqual([
      ["5", "5 minutes"],
      ["10", "10 minutes"],
      ["15", "15 minutes"],
      ["30", "30 minutes"],
    ]);
    expect(every.value).toBe("15");
    expect(within(form).queryByLabelText("Minute")).toBeNull(); // hourly's
    expect(within(form).queryByLabelText("Time")).toBeNull();
    const hint = form.querySelector(`#${every.id}-hint`)?.textContent ?? form.textContent ?? "";
    expect(hint).toMatch(/requests to the source/);
    expect(hint).toMatch(/slow/);
    const sent = () => api.filter((c) => c.method === "PATCH").map((c) => (c.body as { schedule: unknown }).schedule);
    fireEvent.change(every, { target: { value: "10" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent()).toEqual([MINUTES]));
  });

  it("opens the form with the stored interval", async () => {
    stubDetail({ schedule: MINUTES });
    const form = await openForm();
    expect(select(form, "Schedule").value).toBe("minutes");
    expect(select(form, "Interval").value).toBe("10");
  });

  it("puts a schedule.every refusal under the interval", async () => {
    stubDetail(
      { schedule: MINUTES },
      {
        [`PATCH ${DS}/d1`]: json(
          { error: { code: "schedule_invalid", type: "invalid_request_error", message: "schedule.every: every must be 5, 10, 15 or 30" } },
          422,
        ),
      },
    );
    const form = await openForm();
    const every = select(form, "Interval");
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(every.getAttribute("aria-invalid")).toBe("true"));
    expect(form.querySelector(`#${every.id}-error`)?.textContent).toContain("every must be 5, 10, 15 or 30");
  });

  it("says the schedule in words in the list and on the source page", async () => {
    stubApi({ [`GET ${DS}`]: { data: [source({ schedule: MINUTES })] } });
    renderGov("developer", "edit", <DataSourcesPage />);
    expect((await screen.findByTestId("data-source-politikalar")).textContent).toContain("Every 10 minutes");
    cleanup();
    stubDetail({ schedule: MINUTES });
    renderGov("developer", "edit", <DataSourcePage />);
    expect((await screen.findByTestId("data-source-summary")).textContent).toContain("Every 10 minutes");
  });

  it("names the delta mode 'New and changed' everywhere", async () => {
    stubDetail();
    const form = await openForm();
    expect(select(form, "Sync mode").selectedOptions[0].textContent).toBe("New and changed");
    expect(form.textContent).toContain("new or changed since the last sync");
    expect(screen.getByTestId("data-source-summary").textContent).toContain("New and changed");
    const sync = screen.getByTestId("data-source-sync");
    expect(sync.textContent).toContain("New and changed");
    expect(sync.textContent).toContain("new or changed since the last sync");
    expect((await screen.findByTestId("data-source-run-raw")).textContent).toContain("new and changed");
    expect(document.body.textContent).not.toMatch(/changes only/i);
    for (const texts of [tr.DataSources.form.syncModes, tr.DataSources.syncModes, tr.DataSources.sync.modes]) {
      expect(texts.delta).toBe("Yeni ve değişenler");
    }
  });

  it("says in the list and on the source page that a refused sign-in stopped the schedule", async () => {
    // A later silver run clears last_error: the notice does not depend on it.
    const stopped = { schedule: MINUTES, schedule_stopped: "source_auth_failed", last_error: null };
    stubApi({ [`GET ${DS}`]: { data: [source(stopped), source({ id: "d2", key: "diger", schedule_stopped: null })] } });
    renderGov("developer", "edit", <DataSourcesPage />);
    const row = await screen.findByTestId("data-source-politikalar");
    const short = within(row).getByTestId("schedule-stopped").textContent;
    expect(short).toMatch(/refused/);
    expect(short).toMatch(/credentials/);
    expect(short).toMatch(/Sync now/);
    expect(within(screen.getByTestId("data-source-diger")).queryByTestId("schedule-stopped")).toBeNull();
    cleanup();
    stubDetail(stopped);
    renderGov("developer", "edit", <DataSourcePage />);
    const notice = await screen.findByRole("alert");
    expect(notice.textContent).toBe(en.DataSources.scheduleStopped.source_auth_failed.detail);
    expect(notice.textContent).toMatch(/Edit/);
    expect(notice.textContent).toMatch(/Sync now/);
    cleanup();
    stubDetail({ schedule_stopped: null, last_error: "source_auth_failed" });
    renderGov("developer", "edit", <DataSourcePage />);
    await screen.findByTestId("data-source-summary");
    expect(screen.queryByTestId("schedule-stopped")).toBeNull();
  });

  it("has the Turkish texts, with the names of the buttons they mention", () => {
    const t = tr.DataSources;
    expect(t.schedule.minutes).toBe("{every} dakikada bir");
    expect(t.form.scheduleKinds.minutes).toBe("Birkaç dakikada bir");
    expect(t.scheduleStopped.source_auth_failed.detail).toContain(t.edit);
    for (const text of [t.scheduleStopped.source_auth_failed.row, t.scheduleStopped.source_auth_failed.detail]) {
      expect(text).toContain(t.sync.start);
      expect(text).toMatch(/kimlik bilgileri/);
    }
  });
});
