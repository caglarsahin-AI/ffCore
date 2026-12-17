// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ReindexForm } from "@/components/reindex-form";
import { ReindexStatusView } from "@/components/reindex-status";

import { P, renderGov, stubApi } from "./gov-support";

// FOLLOWUP-323: one rebuild at a time per knowledge base. While the API says the open rebuild
// holds the lock (`locked`), the button is closed and says why; it can be cancelled. The console
// measures no time itself (R-323-0001 MAJOR-1).

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const AT = "2026-12-17T08:00:00Z";
const fresh = () => new Date().toISOString();
const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
const status = (over: Record<string, unknown> = {}) =>
  ({
    job_id: "j", layer: "gold", full: true, preset: null, status: "running", documents: 10, done: 3, failed: 0,
    requested_at: AT, started_at: AT, updated_at: fresh(), finished_at: null, error: null, cancel_requested: false,
    locked: true, ...over,
  }) as React.ComponentProps<typeof ReindexStatusView>["status"];

function form(over: Record<string, unknown> | null, { access = "edit" as "edit" | "read", locale = "en" as "en" | "tr" } = {}) {
  const last = over === null ? null : status(over);
  renderGov("admin", access, <ReindexForm projectId="p1" kbId="kb1" last={last} />, { locale });
  return screen.getByTestId("reindex-button") as HTMLButtonElement;
}

describe("test_323_rebuild_lock", () => {
  it.each([
    [{ status: "queued", done: 0, started_at: null }],
    [{ status: "running" }],
    [{ status: "running", updated_at: ago(9) }],
    // A slice that waits behind others in the queue, or one long document: the API still says so.
    [{ status: "running", updated_at: ago(45) }],
  ])("closes the button and says why while %o", (over) => {
    const button = form(over);
    expect(button.disabled).toBe(true);
    const reason = screen.getByTestId("reindex-locked");
    expect(reason.textContent).toMatch(/A rebuild of this knowledge base is queued or running/);
    expect(button.getAttribute("aria-describedby")).toBe(reason.id);
  });

  it.each([
    [null],
    [{ status: "completed", done: 10, finished_at: AT, locked: false }],
    [{ status: "failed", finished_at: AT, error: "vector_store_unavailable", locked: false }],
    [{ status: "cancelled", finished_at: AT, locked: false }],
    // Abandoned by the API's measure: its worker is gone.
    [{ status: "running", updated_at: ago(90), locked: false }],
  ])("opens the button for %o", (over) => {
    expect(form(over).disabled).toBe(false);
    expect(screen.queryByTestId("reindex-locked")).toBeNull();
  });

  it("keeps the stale hint as information only", () => {
    form({ status: "running", updated_at: ago(30) });
    expect(screen.getByTestId("reindex-stale")).toBeTruthy();
    expect(screen.getByTestId("reindex-button").hasAttribute("disabled")).toBe(true);
  });

  // R-323-0002 NIT-2: hours in the queue are usual; while the API says the lock holds, the note
  // speaks of the queue, not of a worker that may have stopped.
  it("says that a quiet rebuild that holds the lock waits for its turn", () => {
    form({ status: "running", updated_at: ago(30) });
    const note = screen.getByTestId("reindex-stale").textContent ?? "";
    expect(note).toMatch(/waiting for its turn in the ingest queue/);
    expect(note).not.toMatch(/stopped/);
    expect(screen.queryByTestId("reindex-abandoned")).toBeNull();
  });

  it("says that a rebuild the API gave up on is taken as stopped", () => {
    form({ status: "running", updated_at: ago(90), locked: false });
    expect(screen.getByTestId("reindex-abandoned").textContent).toMatch(/taken as stopped/);
    expect(screen.queryByTestId("reindex-stale")).toBeNull();
  });

  it("writes both notes in Turkish too", () => {
    form({ status: "running", updated_at: ago(30) }, { locale: "tr" });
    expect(screen.getByTestId("reindex-stale").textContent).toMatch(/kuyrukta sırasını bekliyor/);
    cleanup();
    form({ status: "running", updated_at: ago(90), locked: false }, { locale: "tr" });
    expect(screen.getByTestId("reindex-abandoned").textContent).toMatch(/durmuş sayılıyor/);
  });

  it("cancels the open rebuild", async () => {
    const calls = stubApi({ [`POST ${P}/knowledge-bases/kb1/reindex/cancel`]: status({ cancel_requested: true }) });
    form({ status: "running" });
    fireEvent.click(screen.getByTestId("reindex-cancel"));
    await waitFor(() => expect(calls.some((call) => call.method === "POST" && call.path.endsWith("/reindex/cancel"))).toBe(true));
  });

  it("cancels a stale rebuild too, whose worker may be gone", () => {
    form({ status: "running", updated_at: ago(90), locked: false });
    expect((screen.getByTestId("reindex-cancel") as HTMLButtonElement).disabled).toBe(false);
  });

  it("offers no cancel for a finished rebuild, and none to a reader", () => {
    form({ status: "completed", finished_at: AT });
    expect(screen.queryByTestId("reindex-cancel")).toBeNull();
    cleanup();
    form({ status: "running" }, { access: "read" });
    expect((screen.getByTestId("reindex-cancel") as HTMLButtonElement).disabled).toBe(true);
  });

  it("says that a cancel was asked and does not ask twice", () => {
    form({ status: "running", cancel_requested: true });
    expect((screen.getByTestId("reindex-cancel") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByTestId("reindex-cancel-requested").textContent).toMatch(/stops after the document/);
  });

  it("shows a cancelled rebuild", () => {
    renderGov("admin", "edit", <ReindexStatusView status={status({ status: "cancelled", finished_at: AT })} />);
    expect(screen.getByRole("status").textContent).toBe("Cancelled");
    expect(screen.queryByTestId("reindex-stale")).toBeNull();
  });

  it("is written in Turkish too", () => {
    form({ status: "running" }, { locale: "tr" });
    expect(screen.getByTestId("reindex-locked").textContent).toMatch(/Bu bilgi tabanında bir yeniden üretim/);
    expect(screen.getByTestId("reindex-cancel").textContent).toBe("Yeniden üretimi iptal et");
  });
});
