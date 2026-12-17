// @vitest-environment jsdom
import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InstallationView } from "@/components/installation-view";
import { gateReason } from "@/lib/knowledge";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { renderGov, stubApi } from "./gov-support";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }), usePathname: () => "/system-status" }));

const URL = "GET /api/v1/installation";

const conversion = (over: Record<string, unknown> = {}) => ({
  threads: 6,
  cpu_limit_seconds: 4320,
  cpu_limit_source: "computed",
  docling_timeout_seconds: 300,
  timeout_seconds: 600,
  parallel_documents: 1,
  threads_total: 6,
  cores: 20,
  over_cores: false,
  ...over,
});

function installation(over: Record<string, unknown> = {}) {
  return {
    vector_store: { backend: "pgvector", ok: true, code: null },
    components: [],
    models: { embedding: { name: "BAAI/bge-m3", revision: null }, rerank: { name: "BAAI/bge-reranker-v2-m3", revision: null }, ner: null, stand_ins: false },
    conversion: conversion(over),
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("test_337_conversion_settings", () => {
  it("shows threads, the CPU limit with its source, Docling's time and the sum against the cores", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />);
    const section = await screen.findByTestId("installation-conversion");
    expect(within(section).getByTestId("conversion-threads").textContent).toContain("6");
    const cpu = within(section).getByTestId("conversion-cpu-limit").textContent ?? "";
    expect(cpu).toContain("4320");
    expect(cpu).toContain(en.Installation.conversion.sources.computed);
    expect(within(section).getByTestId("conversion-docling").textContent).toContain("300");
    const sum = within(section).getByTestId("conversion-total");
    expect(sum.textContent).toBe(en.Installation.conversion.totalValue.replace("{documents}", "1").replace("{threads}", "6").replace("{total}", "6").replace("{cores}", "20"));
    expect(sum.dataset.over).toBe("false");
    expect(screen.queryByTestId("conversion-over")).toBeNull();
    expect(section.textContent).toContain(en.Installation.conversion.coresInfo);
  });

  it("warns when documents x threads is above the cores", async () => {
    stubApi({ [URL]: installation({ threads: 8, threads_total: 8, cores: 4, over_cores: true, cpu_limit_source: "explicit", cpu_limit_seconds: 3600 }) });
    renderGov("admin", "read", <InstallationView />);
    const warning = await screen.findByTestId("conversion-over");
    expect(warning.getAttribute("role")).toBe("alert");
    expect(warning.textContent).toBe(en.Installation.conversion.over.replace("{total}", "8").replace("{cores}", "4"));
    expect(screen.getByTestId("conversion-cpu-limit").textContent).toContain(en.Installation.conversion.sources.explicit);
  });

  it("offers nothing to change", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />);
    const section = await screen.findByTestId("installation-conversion");
    expect(section.querySelectorAll("button, input, select, textarea")).toHaveLength(0);
  });

  it("is written in Turkish too", async () => {
    stubApi({ [URL]: installation({ over_cores: true, threads_total: 8, cores: 4 }) });
    renderGov("admin", "read", <InstallationView />, { locale: "tr" });
    const section = await screen.findByTestId("installation-conversion");
    expect(section.textContent).toContain(tr.Installation.conversion.title);
    expect(screen.getByTestId("conversion-over").textContent).toBe(tr.Installation.conversion.over.replace("{total}", "8").replace("{cores}", "4"));
    expect(Object.keys(tr.Installation.conversion).sort()).toEqual(Object.keys(en.Installation.conversion).sort());
  });

  it("names an attachment never started for its document's budget, not a timeout", () => {
    expect(gateReason("attachment_budget").key).toBe("attachmentBudget");
    expect(gateReason("timeout").key).toBe("conversionTimeout");
  });
});
