// @vitest-environment jsdom
import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import DataSourcesPage from "@/app/(console)/data-sources/page";
import DataSourcePage from "@/app/(console)/data-sources/[sourceId]/page";
import en from "@/messages/en.json";
import tr from "@/messages/tr.json";

import { renderGov, stubApi } from "./gov-support";
import { DS, item, mapping, run, source } from "./sources-support";

// 325 (R-325-0001 MAJOR-1, K-106-0089): with INGEST_NAME_MASKING=false (the default) a source that
// asked pii_ner is converted with pii_regex. The form says so from the source's
// `effective_text_filter`; for a new source the pii_ner hint says that names depend on the setting.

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

const hint = () => document.getElementById("ds-text-filter-hint")?.textContent ?? "";

async function editForm(over: Record<string, unknown>, locale: "en" | "tr" = "en") {
  stubApi({
    [`GET ${DS}/d1`]: source(over),
    [`GET ${DS}/d1/runs`]: { data: [run()] },
    [`GET ${DS}/d1/items`]: { data: [item()], total: 1 },
    [`GET ${DS}/d1/acl-mappings`]: { data: [mapping()] },
    [`GET ${DS}/d1/acl-groups`]: { data: [], unmapped: 0, wildcard: false },
    "GET /api/v1/projects/p1/members": { data: [] },
    "GET /api/v1/projects/p1/knowledge-bases": { data: [] },
  });
  renderGov("admin", "edit", <DataSourcePage />, { locale });
  fireEvent.click(await screen.findByTestId("data-source-edit"));
  return within(await screen.findByTestId("data-source-form"));
}

describe("test_325_name_masking_hint", () => {
  it.each([
    ["en", en],
    ["tr", tr],
  ] as const)("says names are not masked when pii_ner is applied as pii_regex (%s)", async (locale, messages) => {
    const T = messages.DataSources.form;
    await editForm({ text_filter: "pii_ner", effective_text_filter: "pii_regex", text_filter_locked: true }, locale);
    expect(hint()).toContain(T.textFilterNamesOff);
    expect(hint()).toContain(T.textFilterLocked);
    expect(hint()).not.toContain(T.textFilterHints.pii_ner);
  });

  it("keeps the usual hint when the installation masks names", async () => {
    const T = en.DataSources.form;
    await editForm({ text_filter: "pii_ner", effective_text_filter: "pii_ner", text_filter_locked: false });
    expect(hint()).toBe(T.textFilterHints.pii_ner);
    expect(hint()).not.toContain(T.textFilterNamesOff);
  });

  it("tells a new source that pii_ner masks names only when the installation says so", async () => {
    const T = en.DataSources.form;
    stubApi({
      [`GET ${DS}`]: { data: [] },
      "GET /api/v1/projects/p1/knowledge-bases": { data: [{ id: "kb1", key: "kb", name: "KB" }] },
    });
    renderGov("admin", "edit", <DataSourcesPage />);
    fireEvent.click(await screen.findByTestId("primary-action"));
    const form = within(await screen.findByTestId("data-source-form"));
    fireEvent.change(form.getByLabelText(T.text_filter, { exact: true }), { target: { value: "pii_ner" } });
    expect(hint()).toBe(T.textFilterHints.pii_ner);
    for (const messages of [en, tr]) {
      expect(messages.DataSources.form.textFilterHints.pii_ner).toContain("INGEST_NAME_MASKING");
      expect(messages.DataSources.form.textFilterNamesOff).toContain("INGEST_NAME_MASKING=false");
    }
  });

  // R-325-0002 NIT-1: the option label says names only on a condition, and the hint names what
  // stays masked instead of pointing at a text that is not on the screen.
  it.each([
    ["en", en, "when the installation masks them", "above"],
    ["tr", tr, "kurulum maskeliyorsa", "yukarıdaki"],
  ] as const)("label and hint for pii_ner hold with the setting off (%s)", (_locale, messages, condition, pointer) => {
    const T = messages.DataSources.form;
    expect(T.textFilters.pii_ner).toContain(condition);
    expect(T.textFilters.pii_ner).toContain("(pii_ner)");
    expect(T.textFilterHints.pii_ner).not.toContain(pointer);
    expect(T.textFilterHints.pii_ner).toContain("IBAN");
  });
});
