// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InstallationView } from "@/components/installation-view";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { refusal, renderGov, stubApi } from "./gov-support";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }), usePathname: () => "/system-status" }));

// FOLLOWUP-339: the converter's thread count is the one Installation value a writing superadmin
// changes in the console; the rest stays read only.
const GET = "GET /api/v1/installation";
const PUT = "PUT /api/v1/installation/conversion/threads";
const DELETE = "DELETE /api/v1/installation/conversion/threads";
const c = en.Installation.conversion;

function installation(over: Record<string, unknown> = {}) {
  return {
    vector_store: { backend: "pgvector", ok: true, code: null },
    components: [],
    models: { embedding: { name: "BAAI/bge-m3", revision: null }, rerank: { name: "BAAI/bge-reranker-v2-m3", revision: null }, ner: null, stand_ins: false },
    conversion: {
      threads: 4,
      threads_source: "environment",
      threads_environment: 4,
      threads_max: 64,
      cpu_limit_seconds: 2880,
      cpu_limit_source: "computed",
      layout_timeout_seconds: 300,
      timeout_seconds: 600,
      parallel_documents: 1,
      threads_total: 4,
      cores: 8,
      over_cores: false,
      ...over,
    },
  };
}

const writer = () => renderGov("admin", "edit", <InstallationView />, { superadmin: true });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("test_339_console_threads", () => {
  it("says where the value comes from", async () => {
    stubApi({ [GET]: installation({ threads: 6, threads_source: "console", threads_total: 6 }) });
    renderGov("admin", "read", <InstallationView />);
    const source = await screen.findByTestId("conversion-threads-source");
    expect(source.dataset.source).toBe("console");
    expect(source.textContent).toContain(c.threadsSources.console);
    expect(screen.getByTestId("conversion-threads").textContent).toContain(c.threadsEnvironment.replace("{value}", "4"));
  });

  it("offers no change to a project admin or a read-only superadmin", async () => {
    for (const superadmin of [false, true]) {
      stubApi({ [GET]: installation() });
      renderGov("admin", superadmin ? "read" : "edit", <InstallationView />, { superadmin });
      const section = await screen.findByTestId("installation-conversion");
      expect(section.querySelectorAll("button, input, select, textarea")).toHaveLength(0);
      cleanup();
    }
  });

  it("saves a new value for a writing superadmin and shows the answer", async () => {
    let saved = false;
    const calls = stubApi({
      [GET]: () => (saved ? installation({ threads: 6, threads_source: "console", threads_total: 6, cpu_limit_seconds: 4320 }) : installation()),
      [PUT]: () => {
        saved = true;
        return { threads: 6, source: "console", environment: 4 };
      },
    });
    writer();
    const input = await screen.findByLabelText(c.edit);
    expect((input as HTMLInputElement).value).toBe("4");
    expect(input.getAttribute("min")).toBe("1");
    expect(input.getAttribute("max")).toBe("64");
    fireEvent.change(input, { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: c.save }));
    await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ threads: 6 });
    await waitFor(() => expect(screen.getByTestId("conversion-threads-source").dataset.source).toBe("console"));
    expect(screen.getByTestId("conversion-cpu-limit").textContent).toContain("4320");
    expect(screen.getByTestId("conversion-saved").textContent).toBe(c.saved);
  });

  it("returns to the environment value", async () => {
    let reset = false;
    const calls = stubApi({
      [GET]: () => (reset ? installation() : installation({ threads: 6, threads_source: "console", threads_total: 6 })),
      [DELETE]: () => {
        reset = true;
        return { threads: 4, source: "environment", environment: 4 };
      },
    });
    writer();
    fireEvent.click(await screen.findByRole("button", { name: c.reset }));
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    await waitFor(() => expect(screen.getByTestId("conversion-threads-source").dataset.source).toBe("environment"));
    // Nothing to return to when the environment's value is already in effect.
    expect(screen.queryByRole("button", { name: c.reset })).toBeNull();
  });

  it("warns before saving a sum above the cores, and saves it anyway", async () => {
    const calls = stubApi({ [GET]: installation({ cores: 8 }), [PUT]: { threads: 12, source: "console", environment: 4 } });
    writer();
    const input = await screen.findByLabelText(c.edit);
    fireEvent.change(input, { target: { value: "12" } });
    const warning = screen.getByTestId("conversion-over-planned");
    expect(warning.textContent).toBe(c.overPlanned.replace("{total}", "12").replace("{cores}", "8"));
    const save = screen.getByRole("button", { name: c.save });
    expect(save.hasAttribute("disabled")).toBe(false);
    fireEvent.click(save);
    await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
  });

  it("refuses out of range before asking the API", async () => {
    const calls = stubApi({ [GET]: installation() });
    writer();
    const input = await screen.findByLabelText(c.edit);
    for (const value of ["0", "65", ""]) {
      fireEvent.change(input, { target: { value } });
      expect(screen.getByRole("button", { name: c.save }).hasAttribute("disabled")).toBe(true);
      expect(screen.getByTestId("conversion-range").textContent).toBe(c.range.replace("{max}", "64"));
    }
    expect(calls.filter((call) => call.method === "PUT")).toHaveLength(0);
  });

  it("says a refusal of the API", async () => {
    stubApi({ [GET]: installation(), [PUT]: refusal(403, "insufficient_role") });
    writer();
    const input = await screen.findByLabelText(c.edit);
    fireEvent.change(input, { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: c.save }));
    const error = await screen.findByTestId("conversion-error");
    expect(error.getAttribute("role")).toBe("alert");
  });

  it("tells when a new value applies", async () => {
    stubApi({ [GET]: installation() });
    writer();
    const section = await screen.findByTestId("installation-conversion");
    expect(section.textContent).toContain(c.applies);
    expect(section.textContent).not.toContain(c.change);
  });

  // R-339-0001 MAJOR-1: a row changed by hand keeps the page up and stays repairable here.
  const invalid = () => installation({ threads_source: "invalid", threads_stored: "0", threads_error: "installation_setting_invalid" });

  it("says an invalid stored value and its code to every reader", async () => {
    stubApi({ [GET]: invalid() });
    renderGov("admin", "read", <InstallationView />);
    const alert = await screen.findByTestId("conversion-invalid");
    expect(alert.getAttribute("role")).toBe("alert");
    expect(alert.textContent).toBe(c.invalid.replace("{stored}", "0").replace("{code}", "installation_setting_invalid"));
    expect(screen.getByTestId("conversion-threads-source").dataset.source).toBe("invalid");
    expect(screen.getByTestId("conversion-threads-source").textContent).toContain(c.threadsSources.invalid);
    expect(screen.getByTestId("installation-store")).toBeTruthy();
  });

  it("lets a writing superadmin repair an invalid value either way", async () => {
    let fixed = false;
    const calls = stubApi({
      [GET]: () => (fixed ? installation() : invalid()),
      [DELETE]: () => {
        fixed = true;
        return { threads: 4, source: "environment", environment: 4 };
      },
    });
    writer();
    expect(await screen.findByRole("button", { name: c.save })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: c.reset }));
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    await waitFor(() => expect(screen.queryByTestId("conversion-invalid")).toBeNull());
  });

  it("is written in Turkish too", async () => {
    stubApi({ [GET]: installation({ threads_source: "console", threads: 6 }) });
    renderGov("admin", "edit", <InstallationView />, { superadmin: true, locale: "tr" });
    expect(await screen.findByLabelText(tr.Installation.conversion.edit)).toBeTruthy();
    expect(screen.getByTestId("conversion-threads-source").textContent).toContain(tr.Installation.conversion.threadsSources.console);
    const keys = (o: Record<string, unknown>): string[] => Object.entries(o).flatMap(([k, v]) => (typeof v === "object" ? keys(v as Record<string, unknown>).map((s) => `${k}.${s}`) : [k]));
    expect(keys(tr.Installation.conversion).sort()).toEqual(keys(en.Installation.conversion).sort());
    expect(within(screen.getByTestId("installation-conversion")).getByRole("button", { name: tr.Installation.conversion.reset })).toBeTruthy();
  });
});
