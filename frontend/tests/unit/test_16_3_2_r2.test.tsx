// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";

import { json, renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 16-3-2 r2 (R-16-0029, K-16-0066): an item's link to its source is a link only for http(s)
// (MINOR-1, the reviewer's probe D addresses); a `schedule_invalid` refusal lands under the
// schedule field it names (MINOR-2); the form's text areas share the inputs' background (NOTE-3).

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

const URLS = [
  ["javascript:alert(document.domain)", null],
  ["data:text/html,<script>alert(1)</script>", null],
  ["vbscript:msgbox(1)", null],
  ["//evil.example/x", null],
  ["https://confluence.example.internal/pages/1", "https://confluence.example.internal/pages/1"],
] as const;

function stubDetail(extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET ${DS}/d1`]: source(),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: {
      data: URLS.map(([external_url], i) => item({ id: `it${i}`, external_url, title: `T${i}` })),
      total: URLS.length,
    },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
    ...extra,
  });
}

describe("test_16_3_2_r2", () => {
  it("links an item to its source only for http(s) addresses", async () => {
    stubDetail();
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Items" }));
    const rows = await screen.findAllByTestId("data-source-item");
    expect(rows).toHaveLength(URLS.length);
    rows.forEach((row, i) => {
      const link = row.querySelector("a[target=_blank]");
      expect(link?.getAttribute("href") ?? null, URLS[i][0]).toBe(URLS[i][1]);
    });
  });

  it("puts a schedule_invalid refusal under the Time field it names", async () => {
    stubDetail({
      [`PATCH ${DS}/d1`]: json({ error: { code: "schedule_invalid", type: "invalid_request_error", message: "schedule.at: at must be HH:MM (UTC)" } }, 422),
    });
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    const time = within(form).getByLabelText("Time");
    fireEvent.change(time, { target: { value: "25:00" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(time.getAttribute("aria-invalid")).toBe("true"));
    const error = form.querySelector(`#${time.id}-error`);
    expect(error?.textContent).toMatch(/schedule is not valid/i);
    expect(error?.textContent).toContain("at must be HH:MM");
  });

  it("gives the form's text areas the inputs' background", async () => {
    stubDetail();
    renderGov("admin", "edit", <DataSourcePage />);
    fireEvent.click(await screen.findByTestId("data-source-edit"));
    const form = await screen.findByTestId("data-source-form");
    const spaces = within(form).getByLabelText("Spaces");
    const address = within(form).getByLabelText("Address");
    expect(spaces.tagName).toBe("TEXTAREA");
    expect(spaces.className).toContain("bg-transparent");
    expect(spaces.className).not.toContain("bg-background");
    expect(address.className).toContain("bg-transparent");
  });
});
