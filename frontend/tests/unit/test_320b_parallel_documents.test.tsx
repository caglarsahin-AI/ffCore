// @vitest-environment jsdom
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 320b: how many documents of a source a run works on at once (1..8, default 3). The Edit form
// changes it also on a source that has read (unlike the text filter), the page shows it, and both
// languages say what it costs (a converter process and its memory per document).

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
    [`GET ${DS}/d1`]: source({ parallel_documents: 3, ...over }),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
    ...extra,
  });
}

async function openForm(locale: "en" | "tr" = "en") {
  renderGov("admin", "edit", <DataSourcePage />, { locale });
  fireEvent.click(await screen.findByTestId("data-source-edit"));
  return screen.findByTestId("data-source-form");
}

const M = en.DataSources;

describe("test_320b_parallel_documents", () => {
  it("shows the value on the source's page", async () => {
    stubDetail({ parallel_documents: 5 });
    renderGov("admin", "edit", <DataSourcePage />);
    const value = await screen.findByTestId("data-source-parallel-documents");
    expect(value.textContent).toBe("5");
    expect(screen.getByText(M.parallelDocuments)).toBeTruthy();
  });

  it("changes it on a source that has read, and sends only the number", async () => {
    const api = stubDetail({ text_filter_locked: true }, { [`PATCH ${DS}/d1`]: source({ parallel_documents: 5 }) });
    const form = await openForm();
    const field = within(form).getByLabelText(M.form.parallel_documents) as HTMLInputElement;
    expect(field.value).toBe("3");
    expect(field.disabled).toBe(false);
    expect(field.min).toBe("1");
    expect(field.max).toBe("8");
    const hint = form.querySelector(`#${field.id}-hint`)?.textContent ?? "";
    expect(hint).toBe(M.form.parallelDocumentsHint);
    fireEvent.change(field, { target: { value: "5" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "PATCH");
      expect((sent?.body as { parallel_documents?: number } | undefined)?.parallel_documents).toBe(5);
    });
  });

  it.each(["0", "9", "2.5", ""])("refuses %j without asking the API", async (value) => {
    const api = stubDetail();
    const form = await openForm();
    fireEvent.change(within(form).getByLabelText(M.form.parallel_documents), { target: { value } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    expect(await within(form).findByText(M.form.parallelDocumentsInvalid)).toBeTruthy();
    expect(api.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("starts a new source at 3 and sends it", async () => {
    const api = stubApi({
      [`GET ${DS}`]: { data: [] },
      [`POST ${DS}`]: source({ kind: "fs", deployment: null }),
      "GET /api/v1/projects/p1/knowledge-bases": { data: [{ id: "kb1", key: "kb", name: "KB" }] },
    });
    renderGov("admin", "edit", <DataSourcesPage />, { superadmin: true });
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = await screen.findByTestId("data-source-form");
    expect((within(form).getByLabelText(M.form.parallel_documents) as HTMLInputElement).value).toBe("3");
    fireEvent.change(within(form).getByLabelText("Key"), { target: { value: "klasor" } });
    fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Folder" } });
    await within(form).findByRole("option", { name: "KB" });
    fireEvent.change(within(form).getByLabelText("Knowledge base"), { target: { value: "kb1" } });
    fireEvent.change(within(form).getByLabelText("Kind"), { target: { value: "fs" } });
    fireEvent.change(within(form).getByLabelText("Folder", { exact: true }), { target: { value: "ornek" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      const sent = api.find((c) => c.method === "POST" && c.path === DS);
      expect((sent?.body as { parallel_documents?: number } | undefined)?.parallel_documents).toBe(3);
    });
  });

  it("speaks Turkish too, with the cost of each document", async () => {
    stubDetail();
    const form = await openForm("tr");
    const T = tr.DataSources;
    const field = within(form).getByLabelText(T.form.parallel_documents);
    const hint = form.querySelector(`#${field.id}-hint`)?.textContent ?? "";
    expect(hint).toBe(T.form.parallelDocumentsHint);
    for (const text of [T.form.parallel_documents, T.form.parallelDocumentsHint, T.form.parallelDocumentsInvalid, T.parallelDocuments]) {
      expect(text).toBeTruthy();
    }
    expect(T.form.parallelDocumentsHint).not.toBe(M.form.parallelDocumentsHint);
    expect(M.form.parallelDocumentsHint).toMatch(/memory/);
    expect(T.form.parallelDocumentsHint).toMatch(/belle[kğ]/);
  });
});
