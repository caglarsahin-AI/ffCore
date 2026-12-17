// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ProvidersPage from "@/app/(console)/providers/page";
import { InstallationView } from "@/components/installation-view";
import { ReadinessView } from "@/components/readiness-view";
import type { Readiness } from "@/lib/readiness";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { refusal, renderGov, stubApi } from "./gov-support";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }), usePathname: () => "/providers" }));

const URL = "GET /api/v1/installation";

const row = (component: string, over: Record<string, unknown> = {}) => ({
  component, running: "1.0.0", tested: "1.0.0", state: "same", reason: null, status_code: null, ...over,
});

function installation(over: Record<string, unknown> = {}) {
  return {
    vector_store: { backend: "qdrant", ok: true, code: null },
    components: [
      row("ffcore", { running: "0.2.6", tested: null, state: "reported" }),
      row("postgres", { running: "16.10", tested: "16" }),
      row("qdrant", { running: "1.12.0", tested: "1.11.3", state: "different" }),
      row("redis", { running: null, tested: "7.4.6", state: "unknown", reason: "timeout" }),
      row("litellm", { running: null, tested: "1.80.0", state: "unknown", reason: "not_configured" }),
      row("langfuse", { running: "3.120.0", tested: "3.120.0" }),
    ],
    models: {
      embedding: { name: "BAAI/bge-m3", revision: "5617a9f6" },
      rerank: { name: "BAAI/bge-reranker-v2-m3", revision: null },
      ner: null,
      stand_ins: false,
    },
    conversion: {
      threads: 4, cpu_limit_seconds: 2880, cpu_limit_source: "computed", docling_timeout_seconds: 300, timeout_seconds: 600,
      parallel_documents: 1, threads_total: 4, cores: 8, over_cores: false,
    },
    ...over,
  };
}

const provider = (key: string, driver: string, domains: string[], active = true) => ({
  id: `id-${key}`, key, label: key, description: null, driver, domains, config: {}, supports_test: false,
  is_active: active, project_ids: ["p1"], created_by: "u", created_at: "2026-12-17T08:00:00Z", updated_at: "2026-12-17T08:00:00Z",
});
const spec = (driver: string, domains: string[]) => ({ driver, domains, supports_test: false, fields: [] });

function providersBackend(rows: unknown[], answer: unknown = installation()) {
  return stubApi({
    [URL]: answer,
    "GET /api/v1/providers": { data: rows },
    "GET /api/v1/projects": { data: [{ id: "p1", key: "p1", name: "One" }] },
    "GET /api/v1/provider-drivers": {
      data: [spec("ollama", ["model", "embedding"]), spec("pgvector", ["vector"]), spec("qdrant", ["vector"]), spec("local_fs", ["file"])],
    },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("test_10_7_installation", () => {
  it("shows the store in use, its state and that it is one for every project", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />);
    const store = await screen.findByTestId("installation-store");
    expect(store.textContent).toContain("Qdrant");
    expect(store.textContent).toContain(en.Installation.storeScope);
    expect(store.textContent).toContain("migrate-vectors");
    expect(within(store).getByTestId("store-status").dataset.status).toBe("ok");
  });

  it("says why when the store does not answer", async () => {
    stubApi({ [URL]: installation({ vector_store: { backend: "pgvector", ok: false, code: "vector_store_unavailable" } }) });
    renderGov("admin", "read", <InstallationView />);
    const store = await screen.findByTestId("installation-store");
    expect(store.textContent).toContain("pgvector");
    expect(within(store).getByTestId("store-status").dataset.status).toBe("failed");
    expect(store.textContent).toContain("vector_store_unavailable");
  });

  it("puts running and tested versions side by side; a difference warns, an unknown says why", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />);
    const line = async (name: string) => (await screen.findByTestId(`version-${name}`)) as HTMLElement;
    const cells = async (name: string) => within(await line(name)).getAllByRole("cell").map((c) => c.textContent);
    expect((await cells("postgres")).slice(1, 3)).toEqual(["16.10", "16"]);
    expect((await cells("ffcore")).slice(1, 3)).toEqual(["0.2.6", en.Installation.notCompared]);
    expect((await cells("qdrant")).slice(1, 3)).toEqual(["1.12.0", "1.11.3"]);
    expect((await line("qdrant")).dataset.state).toBe("different");
    expect((await line("qdrant")).textContent).toContain(en.Installation.states.different);
    expect((await cells("redis"))[1]).toBe(en.Installation.unknown);
    expect((await line("redis")).textContent).toContain(en.Installation.reasons.timeout);
    expect((await line("litellm")).textContent).toContain(en.Installation.reasons.not_configured);
  });

  it("names an error answer with its HTTP status, in both languages (R-107-0001 m-1)", async () => {
    const answer = installation({
      components: [row("litellm", { running: null, tested: "1.80.0", state: "unknown", reason: "error_status", status_code: 401 })],
    });
    stubApi({ [URL]: answer });
    renderGov("admin", "read", <InstallationView />);
    const text = (await screen.findByTestId("version-litellm")).textContent;
    expect(text).toContain(en.Installation.reasons.error_status.replace("{status}", "401"));
    expect(text).not.toContain(en.Installation.reasons.version_not_reported);
    cleanup();
    stubApi({ [URL]: answer });
    renderGov("admin", "read", <InstallationView />, { locale: "tr" });
    expect((await screen.findByTestId("version-litellm")).textContent).toContain(
      tr.Installation.reasons.error_status.replace("{status}", "401"),
    );
  });

  it("lists the models, says when there is none, and links to the chat models", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />);
    const models = await screen.findByTestId("installation-models");
    expect(models.textContent).toContain("BAAI/bge-m3");
    expect(models.textContent).toContain("5617a9f6");
    expect(screen.getByTestId("model-ner").textContent).toContain(en.Installation.noNer);
    expect(within(models).getByRole("link").getAttribute("href")).toBe("/models");
    expect(screen.queryByTestId("stand-ins")).toBeNull();
  });

  it("says when stand-in models run instead", async () => {
    const body = installation();
    stubApi({ [URL]: { ...body, models: { ...body.models, stand_ins: true } } });
    renderGov("admin", "read", <InstallationView />);
    expect((await screen.findByTestId("stand-ins")).textContent).toBe(en.Installation.standIns);
  });

  it("offers nothing to change: no button, input or select", async () => {
    stubApi({ [URL]: installation() });
    const { container } = renderGov("admin", "edit", <InstallationView />);
    await screen.findByTestId("installation-store");
    expect(container.querySelectorAll("button, input, select, textarea")).toHaveLength(0);
  });

  it("a failed call is an error on the page, never an empty list", async () => {
    stubApi({ [URL]: () => refusal(500, "internal_error") });
    renderGov("admin", "read", <InstallationView />);
    expect((await screen.findByTestId("query-error")).textContent).toContain("internal_error");
    expect(screen.queryByTestId("installation-store")).toBeNull();
  });

  it("is written in Turkish too", async () => {
    stubApi({ [URL]: installation() });
    renderGov("admin", "read", <InstallationView />, { locale: "tr" });
    expect((await screen.findByTestId("installation-store")).textContent).toContain(tr.Installation.storeScope);
    expect(en.Nav.items.systemStatus).toBe("Installation");
    expect(tr.Nav.items.systemStatus).toBe("Kurulum");
  });

  it("wraps long readiness details instead of scrolling sideways", () => {
    const readiness: Readiness = { kind: "ok", body: { status: "ready", checks: [{ name: "models", status: "ok", code: null, detail: "x".repeat(300) }] } };
    renderGov("admin", "read", <ReadinessView readiness={readiness} />);
    const cell = screen.getByTestId("check-detail");
    expect(cell.className).toContain("whitespace-normal");
    expect(cell.className).not.toContain("whitespace-nowrap");
  });
});

describe("test_10_7_providers", () => {
  it("shows the store in use above the list, read only, also when there is no provider", async () => {
    providersBackend([]);
    renderGov("admin", "edit", <ProvidersPage />);
    const inUse = await screen.findByTestId("vector-store-in-use");
    await waitFor(() => expect(inUse.textContent).toContain("Qdrant"));
    expect(inUse.querySelectorAll("button, input, select")).toHaveLength(0);
    expect(within(inUse).getByRole("link").getAttribute("href")).toBe("/system-status");
  });

  it("keeps the provider list when the installation cannot be read", async () => {
    providersBackend([provider("llm", "ollama", ["model"])], () => refusal(500, "internal_error"));
    renderGov("admin", "edit", <ProvidersPage />);
    expect(await screen.findByTestId("provider-llm")).toBeTruthy();
    expect((await screen.findByTestId("vector-store-in-use")).textContent).toContain("internal_error");
  });

  it("does not offer vector drivers for a new provider", async () => {
    providersBackend([]);
    renderGov("admin", "edit", <ProvidersPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const select = (await screen.findByLabelText(en.Providers.driver)) as HTMLSelectElement;
    expect([...select.options].map((o) => o.value).filter(Boolean)).toEqual(["ollama", "local_fs"]);
  });

  it("keeps an old vector provider in the list, says it has no effect, and it can be deactivated and edited", async () => {
    providersBackend([provider("vec", "qdrant", ["vector"]), provider("llm", "ollama", ["model"])]);
    renderGov("admin", "edit", <ProvidersPage />);
    const old = await screen.findByTestId("provider-vec");
    expect(old.textContent).toContain(en.Providers.vectorNoEffect);
    expect(screen.getByTestId("provider-llm").textContent).not.toContain(en.Providers.vectorNoEffect);
    expect((within(old).getByRole("button", { name: en.Providers.deactivate }) as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(within(old).getByRole("button", { name: en.Providers.edit }));
    expect(((await screen.findByLabelText(en.Providers.driver)) as HTMLSelectElement).value).toBe("qdrant");
  });
});
