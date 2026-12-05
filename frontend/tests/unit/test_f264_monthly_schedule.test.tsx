// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";

import { json, renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// FOLLOWUP-264: a monthly schedule. The form offers "Monthly" with a day of the month (1-28) and
// a UTC time and sends {"kind":"monthly","day":N,"at":"HH:MM"}; a `schedule.day:` refusal lands
// under the day field; the list and the source page say the schedule in words.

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

const MONTHLY = { kind: "monthly", day: 15, at: "03:30" };

function stubDetail(over: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
    ...extra,
  });
}

describe("test_f264_monthly_schedule", () => {
  it("sends a monthly schedule with the day and the time", async () => {
    const api = stubDetail({}, { [`PATCH ${DS}/d1`]: source({ schedule: MONTHLY }) });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    expect(within(form).queryByLabelText("Day of month")).toBeNull();
    fireEvent.change(within(form).getByLabelText("Schedule"), { target: { value: "monthly" } });
    const day = within(form).getByLabelText("Day of month") as HTMLInputElement;
    expect(day.type).toBe("number");
    expect(day.min).toBe("1");
    expect(day.max).toBe("28");
    expect(within(form).queryByLabelText("Day")).toBeNull(); // the weekday is weekly's
    fireEvent.change(day, { target: { value: "15" } });
    fireEvent.change(within(form).getByLabelText("Time"), { target: { value: "03:30" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "PATCH");
      expect((sent?.body as { schedule: unknown })?.schedule).toEqual(MONTHLY);
    });
  });

  it("opens a monthly source's form with its day and time", async () => {
    stubDetail({ schedule: MONTHLY });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    expect((within(form).getByLabelText("Schedule") as HTMLSelectElement).value).toBe("monthly");
    expect((within(form).getByLabelText("Day of month") as HTMLInputElement).value).toBe("15");
    expect((within(form).getByLabelText("Time") as HTMLInputElement).value).toBe("03:30");
  });

  it("puts a schedule.day refusal under the day field", async () => {
    stubDetail(
      { schedule: MONTHLY },
      {
        [`PATCH ${DS}/d1`]: json({ error: { code: "schedule_invalid", type: "invalid_request_error", message: "schedule.day: day must be 1-28" } }, 422),
      },
    );
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    const day = within(form).getByLabelText("Day of month");
    fireEvent.change(day, { target: { value: "31" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(day.getAttribute("aria-invalid")).toBe("true"));
    expect(form.querySelector(`#${day.id}-error`)?.textContent).toContain("day must be 1-28");
  });

  it("says a monthly schedule in words in the list and on the source page", async () => {
    stubApi({ [`GET ${DS}`]: { data: [source({ schedule: MONTHLY })] } });
    renderGov("developer", "edit", <DataSourcesPage />);
    expect((await screen.findByTestId("data-source-politikalar")).textContent).toContain("Monthly on day 15 at 03:30 UTC");
    cleanup();
    stubDetail({ schedule: MONTHLY });
    renderGov("developer", "edit", <DataSourcePage />);
    await waitFor(() => expect(document.body.textContent).toContain("Monthly on day 15 at 03:30 UTC"));
  });
});
