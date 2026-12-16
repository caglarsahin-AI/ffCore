// @vitest-environment jsdom
import { act, cleanup, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import { runPercent } from "@/components/data-sources/source-status";

import { renderGov, stubApi } from "./gov-support";
import { DS, documentStatus, item, mapping, run, source } from "./sources-support";

// 10-6 (FOLLOWUP-310): the source page shows how far the active run is and the state of the
// source's documents; a failed document stays in sight after a run that ended as completed.

vi.mock("next/navigation", () => ({
  useParams: () => ({ sourceId: "d1" }),
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/data-sources/d1",
}));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const active = (layer: string, mode: string, status = "running") => ({ active_run: { id: "r1", layer, mode, status } });

function page(over: Record<string, unknown>, runs: Record<string, unknown>[], counts: Record<string, unknown> = {}) {
  const answers = {
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: runs.map(run) },
    [`GET ${DS}/d1/document-status`]: documentStatus(counts),
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
  };
  stubApi(answers);
  renderGov("developer", "edit", <DataSourcePage />);
  return { answers };
}

const text = async (id: string) => (await screen.findByTestId(id)).textContent;

describe("test_10_6_source_progress", () => {
  it("shows items done, total, percent and errors of the running run", async () => {
    const errors = [{ code: "item_timeout", external_id: "p-1" }];
    page(active("silver", "delta"), [{ layer: "silver", mode: "delta", status: "running", listed: 1240, total: 4295, errors }]);
    expect(await text("active-run-done")).toBe("1,240 of 4,295 items done (28%)");
    expect(screen.getByRole("progressbar", { name: "Progress of the run" }).getAttribute("value")).toBe("28");
    expect(await text("active-run-errors")).toBe("1 error so far");
    expect(await text("run-processed-r1")).toBe("1240 / 4295");
  });

  it("claims no percent when the total is not known", async () => {
    page(active("raw", "delta"), [{ mode: "delta", status: "running", listed: 1240, total: null }]);
    expect(await text("active-run-done")).toContain("1,240 items done");
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(await text("run-processed-r1")).toBe("1240");
  });

  it("shows no numbers for a queued run and for an emptying run", async () => {
    page(active("silver", "full", "queued"), [{ layer: "silver", status: "queued", listed: 0, total: null }]);
    expect(await text("active-run")).toContain("Queued");
    expect(screen.queryByTestId("active-run-done")).toBeNull();
    cleanup();
    page(active("raw", "full"), [{ status: "running", empty: true, listed: 0, total: null }]);
    expect(await text("active-run")).toContain("Running");
    expect(screen.queryByTestId("active-run-done")).toBeNull();
  });

  it("keeps failed documents in sight after a completed run", async () => {
    page({}, [{ layer: "silver", status: "completed" }], { indexed: 4210, skipped: 81, failed: 4 });
    expect(await text("source-documents-failed")).toBe("4");
    expect(screen.getByTestId("source-documents-failed").className).toContain("text-destructive");
    expect(screen.getByTestId("source-documents-timeout").className).not.toContain("text-destructive");
    expect(await text("source-documents-indexed")).toBe("4,210");
    expect(screen.queryByTestId("active-run")).toBeNull();
  });

  it("reads the run and the documents once more when the run ends", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { answers } = page({}, []);
    cleanup();
    // The last numbers are there only once the source has said that nothing runs any more.
    let reads = 0;
    const ended = () => reads > 1;
    stubApi({
      ...answers,
      [`GET ${DS}/d1`]: () => source(++reads > 1 ? {} : active("silver", "full")),
      [`GET ${DS}/d1/runs`]: () => ({ data: [run({ layer: "silver", total: 3, ...(ended() ? { status: "completed", listed: 3 } : { status: "running", listed: 2 }) })] }),
      [`GET ${DS}/d1/document-status`]: () => documentStatus({ indexed: ended() ? 3 : 2 }),
    });
    renderGov("developer", "edit", <DataSourcePage />);
    expect(await text("active-run-done")).toContain("2 of 3");
    await act(() => vi.advanceTimersByTimeAsync(3200));
    await waitFor(() => expect(screen.getByTestId("run-processed-r1").textContent).toBe("3 / 3"));
    expect(await text("source-documents-indexed")).toBe("3");
    expect(screen.queryByTestId("active-run")).toBeNull();
  });

  it("never passes 100 percent and needs a total", () => {
    expect(runPercent({ listed: 12, total: 10 })).toBe(100);
    expect(runPercent({ listed: 999, total: 1000 })).toBe(99);
    expect(runPercent({ listed: 0, total: 0 })).toBeNull();
    expect(runPercent({ listed: 5, total: null })).toBeNull();
  });
});
